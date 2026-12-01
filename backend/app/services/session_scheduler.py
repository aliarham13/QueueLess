import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import engine
from app.services.queue import generate_upcoming_queue_sessions
from settings import settings


logger = logging.getLogger(__name__)

# Stable PostgreSQL advisory lock identifier.
SESSION_SCHEDULER_LOCK_ID = 894636876109


def run_session_generation() -> int:
    connection = engine.connect()
    lock_acquired = False
    db = None

    try:
        lock_acquired = connection.execute(
            text(
                "SELECT pg_try_advisory_lock(:lock_id)"
            ),
            {
                "lock_id": SESSION_SCHEDULER_LOCK_ID,
            },
        ).scalar_one()

        connection.commit()

        if not lock_acquired:
            logger.debug(
                "Another API worker is running the session scheduler."
            )
            return 0

        db = Session(
            bind=connection,
            autoflush=False,
            expire_on_commit=False,
        )

        processed_sessions = generate_upcoming_queue_sessions(
            db=db,
            horizon_days=settings.session_scheduler_horizon_days,
        )

        if processed_sessions:
            logger.info(
                "Session scheduler processed %s queue sessions.",
                processed_sessions,
            )

        return processed_sessions

    finally:
        if db is not None:
            db.close()

        if lock_acquired:
            try:
                connection.execute(
                    text(
                        "SELECT pg_advisory_unlock(:lock_id)"
                    ),
                    {
                        "lock_id": SESSION_SCHEDULER_LOCK_ID,
                    },
                )

                connection.commit()

            except Exception:
                logger.exception(
                    "Failed to release the session scheduler lock."
                )
                connection.invalidate()

        connection.close()


async def run_session_scheduler() -> None:
    logger.info("Queue session scheduler started.")

    while True:
        sweep_task = asyncio.create_task(
            asyncio.to_thread(run_session_generation)
        )

        try:
            await asyncio.shield(sweep_task)

        except asyncio.CancelledError:
            # Wait for an active database sweep to finish before shutdown.
            await sweep_task
            raise

        except Exception:
            logger.exception(
                "Queue session generation failed."
            )

        await asyncio.sleep(
            settings.session_scheduler_interval_seconds
        )