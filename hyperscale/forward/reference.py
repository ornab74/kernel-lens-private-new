"""Collect only clean reference inputs for the forward cohort."""

from ..transport.reference import main
from . import design


if __name__ == "__main__":
    main(design)
