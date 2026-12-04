import type { ReactNode } from "react";

export default function BusinessTemplate({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <div className="ql-page-enter">
      {children}
    </div>
  );
}