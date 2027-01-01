"""Reuse the signed archive, build, seal and delta process for 6.13.12."""

from ..transport.build import main
from . import design


if __name__ == "__main__":
    main(design)
