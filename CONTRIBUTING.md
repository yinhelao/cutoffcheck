# Contributing

Issues and pull requests are welcome.

- Bug reports: include a minimal reproduction (synthetic data only, please --
  never paste private datasets) and your Python version.
- New checks should come with tests, including a case that must FAIL:
  a leakage check that has never caught anything proves nothing.
- Run the test suite before submitting:

      PYTHONPATH=src python -m unittest discover -s tests -v

- Keep the core dependency-free; integrations belong in optional extras.
