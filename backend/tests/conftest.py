import pytest

# Remove the custom event_loop fixture — pytest-asyncio >= 0.23 manages
# event loops natively. The old fixture triggered deprecation warnings
# with asyncio_mode=strict.
