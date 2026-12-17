"""Brings the receipts tests (local-tools/receipts/tests) into `python3 -m unittest discover -s tests`."""
import importlib.util
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "local-tools", "receipts", "tests",
                    "test_receipts.py")


def load_tests(loader, tests, pattern):
    spec = importlib.util.spec_from_file_location("test_receipts", os.path.normpath(PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return loader.loadTestsFromModule(mod)
