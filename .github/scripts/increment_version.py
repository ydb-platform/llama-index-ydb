import argparse

from packaging.version import Version


def increment_version(version: Version, part: str, beta: bool) -> str:
    minor = version.minor
    patch = version.micro
    beta_number = version.pre[1] if version.pre else 0

    if part == "minor" and (patch != 0 or beta_number == 0):
        minor += 1
        patch = 0
        beta_number = 0
    elif part == "patch" and beta_number == 0:
        patch += 1

    suffix = f"b{beta_number + 1}" if beta else ""
    return f"{version.major}.{minor}.{patch}{suffix}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("version", type=Version)
    parser.add_argument("--inc-type", choices=["minor", "patch"], required=True)
    parser.add_argument("--beta", choices=["true", "false"], required=True)
    args = parser.parse_args()

    print(increment_version(args.version, args.inc_type, args.beta == "true"))


if __name__ == "__main__":
    main()
