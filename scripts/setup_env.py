import os
from pathlib import Path
from secrets import token_urlsafe


def main():
    project_dir = Path(__file__).resolve().parent.parent
    template = (project_dir / ".env.example").read_text(encoding="utf-8")
    secrets = {
        "DJANGO_SECRET_KEY": token_urlsafe(48),
        "POSTGRES_PASSWORD": token_urlsafe(32),
    }
    values = []
    for line in template.splitlines():
        name, _, _ = line.partition("=")
        values.append(f"{name}={secrets[name]}" if name in secrets else line)

    try:
        descriptor = os.open(project_dir / ".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("The .env file already exists.")
        return

    with os.fdopen(descriptor, "w", encoding="utf-8") as env_file:
        env_file.write("\n".join(values) + "\n")
    print("Created the local .env file with randomly generated credentials.")


if __name__ == "__main__":
    main()
