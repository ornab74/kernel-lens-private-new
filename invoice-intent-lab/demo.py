"""Replay one policy decision on four synthetic invoice cases."""

import argparse

import numpy as np

from runtime import Book, display
from shared import DATA


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=int, nargs="*", help="case IDs from frozen/example.csv")
    p.add_argument(
        "--c9", choices=["yes", "no"], help="simulate a C9-wide answer on the two-pixel move"
    )
    opt = p.parse_args()
    book = Book.read()
    with np.load(DATA / "later.npz", allow_pickle=False) as f:
        bank = dict(f)
    answer = {"yes": True, "no": False, None: None}[opt.c9]
    for case in opt.case or [9139, 7048, 1420, 8110]:
        if case not in book.rows:
            print("No waiting invoice with ID", case)
            continue
        display(book, case, bank, answer)


if __name__ == "__main__":
    main()
