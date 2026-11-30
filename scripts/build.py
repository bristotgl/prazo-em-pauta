import os
import sys
from pathlib import Path
from secrets import token_urlsafe
from subprocess import run


def main():
    manage = Path(__file__).resolve().parent.parent / "src" / "manage.py"
    env = os.environ.copy()
    env.setdefault("DJANGO_SECRET_KEY", token_urlsafe(48))
    run([sys.executable, str(manage), "check"], env=env, check=True)
    run([sys.executable, str(manage), "collectstatic", "--noinput"], env=env, check=True)


if __name__ == "__main__":
    main()
