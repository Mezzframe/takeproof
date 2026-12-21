"""One small test, so CI has something real to run before the first work order.

pytest exits with code 5 when it finds no tests, which would turn CI red.
"""

import takeproof


def test_package_imports_and_has_a_version():
    assert takeproof.__version__
