"""H21 two-stage hitter model. All state vectors are (hit, power, var_hit, cov, var_power)."""

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logsumexp


def quadrature(order):
    x, w = np.polynomial.hermite_e.hermegauss(order)
    return np.stack(np.meshgrid(x, x), axis=-1).reshape(-1, 2), np.outer(
        w, w
    ).ravel() / (2 * np.pi)


def population(counts):
    """Marginal likelihood for player-season logit pairs with a Cholesky covariance."""
    trials, successes = counts[:, :2], counts[:, 1:]
    nodes, weights = quadrature(17)

    def objective(theta):
        # A row of independent normals maps to (a*z1, b*z1+c*z2).
        u, v, a, b, c = theta
        z = nodes @ np.array([[a, b], [0, c]]) + [u, v]
        terms = successes @ z.T - trials @ np.logaddexp(0, z).T + np.log(weights)
        norm = logsumexp(terms, axis=1)
        post = np.exp(terms - norm[:, None])
        g = post.T @ successes - (post.T @ trials) * expit(z)
        grad = [
            *g.sum(axis=0),
            nodes[:, 0] @ g[:, 0],
            nodes[:, 0] @ g[:, 1],
            nodes[:, 1] @ g[:, 1],
        ]
        return -norm.mean(), -np.array(grad) / len(counts)

    fit = minimize(
        objective,
        [-1.25, -0.6, 0.15, 0, 0.35],
        jac=True,
        method="L-BFGS-B",
        bounds=[(-5, 2), (-5, 2), (0.01, 2), (-2, 2), (0.01, 2)],
        options={"ftol": 1e-13, "gtol": 1e-8},
    )
    if not fit.success or np.max(abs(fit.jac)) > 1e-4:
        raise ValueError(f"Unstable population likelihood: {fit.message}, {fit.jac}")
    u, v, a, b, c = fit.x
    return np.array([u, v, a * a, a * b, b * b + c * c])


def propagate(prior, state, days, half):
    """Stationary Gaussian state with exponential decay to the population."""
    if np.any(days < 0):
        raise ValueError("Future observation")
    if half is None:
        return state.copy()
    rate = np.exp2(-days[:, None] / half)
    result = state - prior
    result[:, :2] *= rate
    result[:, 2:] *= rate**2
    return prior + result


def update(state, counts):
    """Laplace filter, one joint binomial update per player and completion day."""
    u, v, a, b, c = state.T
    pa, h, x = counts.T
    det = a * c - b * b
    ia, ib, ic = c / det, -b / det, a / det
    m, n = u.copy(), v.copy()
    for _ in range(5):
        p, q = expit(m), expit(n)
        A, C = ia + pa * p * (1 - p), ic + h * q * (1 - q)
        D = A * C - ib * ib
        g = h - pa * p - ia * (m - u) - ib * (n - v)
        j = x - h * q - ib * (m - u) - ic * (n - v)
        m += (C * g - ib * j) / D
        n += (A * j - ib * g) / D
    return np.column_stack((m, n, C / D, -ib / D, A / D))


def filter_states(history, queries, prior, half):
    """Only assimilate completed observations through cutoff, forecast at game date."""
    day, pid, counts = history
    cutoff, player, target = queries
    if np.any(cutoff > target - 2) or np.any(np.diff(day) < 0):
        raise ValueError("Invalid knowledge clock")
    people, labels = np.unique(np.concatenate([pid, player]), return_inverse=True)
    obs, ask = np.split(labels, [len(day)])
    state = np.tile(prior, (len(people), 1))
    last = np.zeros(len(people), dtype=int)
    result = np.empty((len(player), 5))
    order = np.argsort(cutoff)
    times = np.union1d(day[day <= cutoff.max()], cutoff)
    end = np.searchsorted(day, times, side="right")
    query_end = np.searchsorted(cutoff[order], times, side="right")
    i = j = 0
    for t, k, l in zip(times, end, query_end, strict=True):
        if i < k:
            ids = obs[i:k]
            before = propagate(prior, state[ids], t - last[ids], half)
            state[ids] = update(before, counts[i:k])
            last[ids] = t
        if j < l:
            idx = order[j:l]
            ids = ask[idx]
            result[idx] = propagate(prior, state[ids], target[idx] - last[ids], half)
        i, j = k, l
    if not np.isfinite(result).all() or np.any(
        result[:, 2] * result[:, 4] <= result[:, 3] ** 2
    ):
        raise ValueError("Invalid latent state")
    return result


def predictive(state, freq, order=5):
    """Average the entire game over a shared logit draw, including the PA count mixture."""
    nodes, w = quadrature(order)
    derivative = np.arange(1, len(freq)) * freq[1:]
    p = np.empty((len(state), 5))
    for i in range(0, len(state), 8192):
        u, v, a, b, c = state[i : i + 8192].T[:, :, None]
        s = np.sqrt(a)
        hit = expit(u + s * nodes[:, 0])
        extra = expit(v + b / s * nodes[:, 0] + np.sqrt(c - b * b / a) * nodes[:, 1])
        no_hit = 1 - hit
        single = hit * (1 - extra)
        over = (
            1
            - np.polynomial.polynomial.polyval(no_hit, freq)
            - single * np.polynomial.polynomial.polyval(no_hit, derivative)
        )
        avg = over @ w
        sd = np.sqrt(np.maximum(0, over**2 @ w - avg**2))
        p[i : i + len(u)] = np.column_stack(
            (avg, sd, no_hit @ w, single @ w, (hit * extra) @ w)
        )
    if not np.allclose(p[:, 2:].sum(axis=1), 1) or np.any((p < 0) | (p > 1)):
        raise ValueError("Invalid predictive probabilities")
    return p
