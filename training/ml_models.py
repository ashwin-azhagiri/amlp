"""Small NumPy estimator for a bounded score, fit by full-batch gradient descent.

Inputs must already be imputed/encoded/scaled by a training-fold pipeline.
Targets and predictions are priority-score points (0..100), not probabilities.
"""
import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.utils.validation import check_is_fitted, validate_data


def sigmoid(z):
    """Stable sigmoid without exp overflow, including extreme finite inputs."""
    z = np.asarray(z, dtype=float)
    result = np.empty_like(z)
    positive = z >= 0
    result[positive] = 1 / (1 + np.exp(-z[positive]))
    exp_z = np.exp(z[~positive])
    result[~positive] = exp_z / (1 + exp_z)
    return result


def bands(scores):
    """Apply score bands without rounding; reject nonfinite/out-of-range scores."""
    scores = np.asarray(scores, dtype=float)
    if not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 100)):
        raise ValueError('Scores must be finite and within 0..100')
    return np.where(scores < 45, 'Low', np.where(scores < 65, 'Medium', 'High'))


def loss_gradient(X, normalized_y, weights, bias, regularization=0.0):
    """Normalized-score MSE + lambda*sum(w**2), and its analytic derivatives."""
    predicted = sigmoid(X @ weights + bias)
    residual = predicted - normalized_y
    loss = np.mean(residual ** 2) + regularization * np.sum(weights ** 2)
    dz = (2.0 / len(normalized_y)) * residual * predicted * (1 - predicted)
    return float(loss), X.T @ dz + 2 * regularization * weights, float(dz.sum())


class ScaledSigmoidRegressor(RegressorMixin, BaseEstimator):
    """100*sigmoid(Xw+b), fit using deterministic full-batch gradient descent."""

    def __init__(self, regularization=0.0, learning_rate=0.05, epochs=5000):
        self.regularization = regularization
        self.learning_rate = learning_rate
        self.epochs = epochs

    def fit(self, X, y):
        if not isinstance(self.epochs, (int, np.integer)) or self.epochs < 1:
            raise ValueError('epochs must be a positive integer')
        if not np.isfinite(self.learning_rate) or self.learning_rate <= 0:
            raise ValueError('learning_rate must be positive and finite')
        if not np.isfinite(self.regularization) or self.regularization < 0:
            raise ValueError('regularization must be nonnegative and finite')
        X, y = validate_data(self, X, y, dtype=float, y_numeric=True)
        if not np.isfinite(y).all() or np.any((y < 0) | (y > 100)):
            raise ValueError('Targets must be finite numeric priority scores in 0..100')
        normalized_y = y / 100
        mean = np.clip(normalized_y.mean(), 1e-6, 1 - 1e-6)
        weights = np.zeros(X.shape[1])
        bias = float(np.log(mean / (1 - mean)))
        history = []
        for _ in range(self.epochs):
            loss, grad_w, grad_b = loss_gradient(
                X, normalized_y, weights, bias, self.regularization)
            if not np.isfinite(loss) or not np.isfinite(grad_w).all() or not np.isfinite(grad_b):
                raise ValueError('Nonfinite training loss/gradient')
            history.append(loss)
            weights -= self.learning_rate * grad_w
            bias -= self.learning_rate * grad_b
        loss, grad_w, grad_b = loss_gradient(
            X, normalized_y, weights, bias, self.regularization)
        if not np.isfinite(loss) or not np.isfinite(weights).all() or not np.isfinite(bias):
            raise ValueError('Nonfinite fitted model')
        self.coef_ = weights
        self.intercept_ = bias
        self.loss_history_ = np.asarray(history + [loss])
        self.n_iter_ = self.epochs
        self.gradient_norm_ = float(np.linalg.norm(np.r_[grad_w, grad_b]))
        predictions = self.predict(X)
        self.diagnostics_ = {
            'initial_loss': history[0], 'final_loss': loss,
            'gradient_norm': self.gradient_norm_, 'epochs': self.epochs,
            'near_endpoint_fraction': float(np.mean((predictions < 0.01) | (predictions > 99.99))),
            'finite': True,
            'optimization_note': 'Fixed epoch budget; gradient norm is reported, not a convergence guarantee.'}
        return self

    def predict(self, X):
        check_is_fitted(self, ['coef_', 'intercept_'])
        X = validate_data(self, X, reset=False, dtype=float)
        return 100 * sigmoid(X @ self.coef_ + self.intercept_)
