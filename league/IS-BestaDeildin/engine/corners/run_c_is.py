import argparse
from harness import dev


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("dev",))
    parser.parse_args()
    dev()
