from datetime import timedelta

SESSION_ABSOLUTE_LIFETIME = timedelta(days=30)
SESSION_IDLE_TIMEOUT = timedelta(days=7)
SESSION_REVALIDATION_INTERVAL = timedelta(hours=1)
LAST_SEEN_WRITE_INTERVAL = timedelta(hours=1)
LOGIN_STATE_LIFETIME = timedelta(minutes=10)
