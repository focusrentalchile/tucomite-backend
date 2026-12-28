"""Background cron for multifamily jobs: recurring topics, due-date reminders, periodic minutes."""

from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)

TICK_SECONDS = 60.0
# Reminders and minutes are idempotent; checking every 10 minutes is plenty.
SLOW_JOB_EVERY_TICKS = 10


def run_all_jobs() -> None:
    """One full pass of every scheduled job (used at startup)."""
    from app.core.database import SessionLocal
    from app.repositories.client_purge import purge_orphaned_client_users
    from app.services.periodic_minutes_service import run_periodic_minutes
    from app.services.recurring_topic_service import run_recurring_generation
    from app.services.invitation_reminder_service import run_invitation_reminders
    from app.services.topic_due_reminder_service import run_due_reminders

    session = SessionLocal()
    try:
        purge_orphaned_client_users(session)
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("Orphaned client user cleanup failed")
    finally:
        session.close()

    run_recurring_generation()
    run_due_reminders()
    run_invitation_reminders()
    run_periodic_minutes()


def start_scheduled_jobs(stop: threading.Event, tick_seconds: float = TICK_SECONDS) -> threading.Thread:
    """Start the background loop; recurring topics every tick, slower jobs every few ticks."""
    from app.services.periodic_minutes_service import run_periodic_minutes
    from app.services.recurring_topic_service import run_recurring_generation
    from app.services.invitation_reminder_service import run_invitation_reminders
    from app.services.topic_due_reminder_service import run_due_reminders

    def loop() -> None:
        tick = 0
        while not stop.wait(tick_seconds):
            tick += 1
            run_recurring_generation()
            if tick % SLOW_JOB_EVERY_TICKS == 0:
                run_due_reminders()
                run_invitation_reminders()
                run_periodic_minutes()

    thread = threading.Thread(target=loop, name="scheduled-jobs", daemon=True)
    thread.start()
    return thread
