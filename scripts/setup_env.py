import os
from argparse import ArgumentParser
from pathlib import Path
from secrets import token_urlsafe


def main():
    parser = ArgumentParser(description="Create a compose environment file with fresh credentials.")
    parser.add_argument("--production", action="store_true", help="Use the hosted demo settings.")
    args = parser.parse_args()
    project_dir = Path(__file__).resolve().parent.parent
    filename = ".env.production" if args.production else ".env"
    template = (project_dir / f"{filename}.example").read_text(encoding="utf-8")
    secrets = {
        "DJANGO_SECRET_KEY": token_urlsafe(48),
        "POSTGRES_PASSWORD": token_urlsafe(32),
    }
    if args.production:
        secrets["POSTGRES_ADMIN_PASSWORD"] = token_urlsafe(32)
    values = []
    for line in template.splitlines():
        name, _, _ = line.partition("=")
        values.append(f"{name}={secrets[name]}" if name in secrets else line)

    try:
        descriptor = os.open(project_dir / filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print(f"The {filename} file already exists.")
        return

    with os.fdopen(descriptor, "w", encoding="utf-8") as env_file:
        env_file.write("\n".join(values) + "\n")
    print(f"Created {filename} with randomly generated credentials.")


if __name__ == "__main__":
    main()
