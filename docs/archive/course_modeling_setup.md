# Python and training setup from course material

Inspected 2026-11-08. Read all code and markdown cells in the two newly supplied
notebooks; did not execute their incomplete TODOs or modify their contents.

| Reference | Packages actually imported | Training/evaluation pattern |
|---|---|---|
| [Homework 1](../../../aml/homework_1.ipynb) | NumPy, Matplotlib | Linear prediction; manual MSE gradients; finite-difference gradient check; full-batch gradient descent; training-only standardization; fixed random seed; MSE/MAE/R² and loss/prediction plots |
| [Homework 2](../../../aml/homework_2-1.ipynb) | PyTorch (`torch`, `torch.nn`), NumPy, Matplotlib, SciPy, scikit-learn | NumPy CNN primitives, then PyTorch CNN/FC training with Adam (`lr=0.003`, batch 64, 60 epochs) and cross-entropy; scikit-learn supplies digits data; SciPy supplies image rotation/correlation |

Homework 1's relevant sections are Tasks 3–5 and its gradient/standardization/
training functions (`mse_gradients`, `numerical_gradients`, `gradient_descent_linear`).
It illustrates learning rate 0.05 with 1,200 epochs, plus experiments over rates.
The template functions contain TODOs; this describes the intended assignment
method, not completed student results.

Homework 2 Part 7 contains the supplied PyTorch training loop: `zero_grad()`,
`loss.backward()`, `opt.step()`. Lecture 1b references PyTorch Adam; lecture 2a
PDF p42 shows PyTorch layers/backpropagation. No direct SciPy optimization call
was found in either notebook. The notebooks do not train a random forest;
scikit-learn is a course package, while that particular estimator is our project
choice (random forests are listed in lecture 1a p6).

## Project choice

- **Scaled-sigmoid score regression:** NumPy with explicit gradients and a small
  full-batch gradient-descent loop, adapting Homework 1's method to a sigmoid
  output. Check the additional chain-rule derivative numerically. Fixed learning
  rate 0.05 and 5,000 epochs are project settings, not copied assignment settings.
- **Random-forest category classification:** scikit-learn, also used for
  preprocessing, group-aware splits and evaluation. Do not reimplement trees.
- **Plots:** Matplotlib for loss history, actual/predicted scores and confusion
  matrices. No notebook UI package is needed to generate these artifacts.
- **Data:** Python's built-in sqlite3 and NumPy; no pandas requirement.

The prior SciPy L-BFGS-B plan is superseded. SciPy is present as a scikit-learn
dependency, but is not the direct sigmoid optimizer. A single regression model's
gradient loop does not require an autodifferentiation/deep-learning framework.

## Reproducible runtime

The user explicitly requested `uv` management of Python and modules.
Project files: [pyproject.toml](../../pyproject.toml), [.python-version](../../.python-version),
[uv.lock](../../uv.lock); `.venv/` is local and ignored.
Python is constrained to 3.12; the created environment uses installed CPython 3.12.3.
Direct dependencies are NumPy, Matplotlib and scikit-learn. The generated lockfile
records their exact versions and all transitive dependencies from public PyPI.

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -v
uv pip check
```

Manage changes through `uv add`/`uv remove`; review changes to both pyproject and
lockfile. Do not install globally or alter sibling homework/DLA environments.
This setup changes no source datasets, SQLite tables, model artifacts or deployed
interfaces. To recreate the environment use `uv sync --locked`; to undo the
environment setup remove only the project `.venv` after closing its processes.

Runtime/import and regression-check results are recorded in
[setup verification](../intake/2026-11-08_uv_setup_checks.json).
