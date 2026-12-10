import pickle
import unittest
import numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from training.ml_models import ScaledSigmoidRegressor, bands, loss_gradient, sigmoid


class ModelTests(unittest.TestCase):
    def test_analytic_gradient(self):
        X = np.array([[1., -2.], [0.5, 3.], [-1., 0.]])
        y = np.array([0., .63, 1.])
        theta = np.array([.2, -.3, .4])
        for regularization in [0., .01]:
            loss, dw, db = loss_gradient(X, y, theta[:-1], theta[-1], regularization)
            numeric = []
            for j in range(3):
                plus, minus = theta.copy(), theta.copy()
                plus[j] += 1e-6; minus[j] -= 1e-6
                lp = loss_gradient(X, y, plus[:-1], plus[-1], regularization)[0]
                lm = loss_gradient(X, y, minus[:-1], minus[-1], regularization)[0]
                numeric.append((lp-lm)/2e-6)
            np.testing.assert_allclose(np.r_[dw, db], numeric, atol=1e-8)
            self.assertTrue(np.isfinite(loss))

    def test_bands_and_fractional_scores(self):
        self.assertEqual(bands([0, 44, 44.99, 45, 64, 64.99, 65, 100]).tolist(),
                         ['Low','Low','Low','Medium','Medium','Medium','High','High'])
        for value in [float('nan'), -1, 101]:
            with self.assertRaises(ValueError): bands([value])

    def test_extreme_sigmoid(self):
        with np.errstate(over='raise', invalid='raise'):
            np.testing.assert_equal(sigmoid([-1e300, 0, 1e300]), [0, .5, 1])

    def test_fit_pipeline_reload(self):
        X = np.linspace(-2, 2, 80)[:,None]
        y = 100 * sigmoid(1.3*X[:,0] - .2)
        estimator = ScaledSigmoidRegressor()
        model = make_pipeline(StandardScaler(), clone(estimator)).fit(X, y)
        predicted = model.predict(X)
        self.assertLess(np.mean(np.abs(y-predicted)), 1)
        self.assertTrue(np.all((predicted >= 0) & (predicted <= 100)))
        fitted = model[-1]
        self.assertLess(fitted.loss_history_[-1], fitted.loss_history_[0])
        self.assertTrue(fitted.diagnostics_['finite'])
        np.testing.assert_equal(pickle.loads(pickle.dumps(model)).predict(X), predicted)
        self.assertFalse(hasattr(estimator, 'coef_'))

    def test_validation(self):
        X = np.ones((3,2))
        for y in [[0,50,101], [0,float('nan'),5]]:
            with self.assertRaises(ValueError): ScaledSigmoidRegressor().fit(X,y)
        for kwargs in [{'epochs':0}, {'learning_rate':0}, {'regularization':-1}]:
            with self.assertRaises(ValueError): ScaledSigmoidRegressor(**kwargs).fit(X,[0,20,30])
        model = ScaledSigmoidRegressor(epochs=2).fit(X,[0,20,100])
        with self.assertRaises(ValueError): model.predict([[1., float('nan')]])


if __name__ == '__main__':
    unittest.main()
