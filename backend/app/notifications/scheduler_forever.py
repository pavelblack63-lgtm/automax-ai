from app.notifications.scheduler import run_forever


if __name__ == "__main__":
    run_forever(interval_seconds=30)
