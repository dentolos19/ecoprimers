from lib import files

directory = files.root() / "prompts"


def load(name: str) -> str:
    return (directory / f"{name}.txt").read_text()
