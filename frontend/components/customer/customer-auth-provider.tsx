
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  customerApiRequest,
  refreshCustomerSession,
  setCustomerAccessToken,
  type Customer,
  type CustomerAuthResponse,
} from "@/lib/api/customer-client";

type CustomerAuthStatus =
  | "loading"
  | "authenticated"
  | "unauthenticated";

interface CustomerAuthContextValue {
  customer: Customer | null;
  status: CustomerAuthStatus;
  isAuthenticated: boolean;
  acceptAuthentication: (
    response: CustomerAuthResponse,
  ) => void;
  refreshSession: () => Promise<Customer | null>;
  logout: () => Promise<void>;
}

const CustomerAuthContext =
  createContext<CustomerAuthContextValue | undefined>(
    undefined,
  );

export function CustomerAuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [customer, setCustomer] =
    useState<Customer | null>(null);

  const [status, setStatus] =
    useState<CustomerAuthStatus>("loading");

  const refreshSession = useCallback(async () => {
    try {
      const response = await refreshCustomerSession();

      setCustomer(response.customer);
      setStatus("authenticated");

      return response.customer;
    } catch {
      setCustomerAccessToken(null);
      setCustomer(null);
      setStatus("unauthenticated");

      return null;
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const acceptAuthentication = useCallback(
    (response: CustomerAuthResponse) => {
      setCustomerAccessToken(response.access_token);
      setCustomer(response.customer);
      setStatus("authenticated");
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      if (customer) {
        await customerApiRequest(
          "/customers/auth/logout",
          {
            method: "POST",
            retryOnUnauthorized: false,
          },
        );
      }
    } finally {
      setCustomerAccessToken(null);
      setCustomer(null);
      setStatus("unauthenticated");
    }
  }, [customer]);

  const value = useMemo<CustomerAuthContextValue>(
    () => ({
      customer,
      status,
      isAuthenticated: status === "authenticated",
      acceptAuthentication,
      refreshSession,
      logout,
    }),
    [
      customer,
      status,
      acceptAuthentication,
      refreshSession,
      logout,
    ],
  );

  return (
    <CustomerAuthContext.Provider value={value}>
      {children}
    </CustomerAuthContext.Provider>
  );
}

export function useCustomerAuth(): CustomerAuthContextValue {
  const context = useContext(CustomerAuthContext);

  if (!context) {
    throw new Error(
      "useCustomerAuth must be used inside CustomerAuthProvider.",
    );
  }

  return context;
}
