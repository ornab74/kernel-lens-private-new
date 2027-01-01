"""Use the same isolated compile and image archive process for 6.14.11."""

from ..transport.build import main
from . import design


if __name__ == "__main__":
    main(design)
