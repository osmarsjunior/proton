"""Allows ``python -m proton``."""

import sys

from .cli import main

sys.exit(main())
