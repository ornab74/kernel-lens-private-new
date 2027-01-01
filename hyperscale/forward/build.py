"""Prepare, compile, seal, archive or restore the forward cohort."""

from ..transport.build import main
from . import design


if __name__ == "__main__":
    main(design)
