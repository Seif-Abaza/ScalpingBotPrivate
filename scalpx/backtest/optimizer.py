"""Parameter optimization — grid search, Bayesian (optuna), genetic algorithm."""

from __future__ import annotations

import itertools
import logging
import random
from typing import Any, Callable, Awaitable

import pandas as pd

log = logging.getLogger("scalpx.backtest.optimizer")


class ParameterOptimizer:
    """Optimize strategy parameters using various search methods.

    Methods:
    - Grid search: Exhaustive search over all parameter combinations
    - Bayesian optimization: Uses optuna (optional dependency)
    - Genetic algorithm: Evolutionary search
    """

    def __init__(
        self,
        backtest_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
        metric: str = "sharpe_ratio",
        higher_is_better: bool = True,
    ):
        """
        Args:
            backtest_fn: Async function that takes a params dict and returns metrics dict
            metric: Metric to optimize (key in the metrics dict)
            higher_is_better: Whether to maximize or minimize the metric
        """
        self._backtest_fn = backtest_fn
        self._metric = metric
        self._higher_is_better = higher_is_better
        self._results: list[dict[str, Any]] = []

    @property
    def results(self) -> list[dict[str, Any]]:
        return list(self._results)

    @property
    def best_params(self) -> dict[str, Any] | None:
        if not self._results:
            return None
        return max(self._results, key=lambda r: r.get("metric_value", float("-inf")))["params"]

    # ─── Grid Search ──────────────────────────────────────────────────────

    async def grid_search(
        self,
        param_grid: dict[str, list[Any]],
        max_combinations: int = 1000,
    ) -> dict[str, Any]:
        """Exhaustive grid search over all parameter combinations.

        Args:
            param_grid: Dict of param_name -> list of values to try
            max_combinations: Safety limit on total combinations

        Returns:
            Dict with best_params, best_metric, and all results
        """
        keys = list(param_grid.keys())
        values = list(param_grid.values())
        combinations = list(itertools.product(*values))

        if len(combinations) > max_combinations:
            log.warning(
                "Grid search: %d combinations exceeds limit %d, sampling",
                len(combinations), max_combinations,
            )
            combinations = random.sample(combinations, max_combinations)

        log.info("Grid search: %d combinations", len(combinations))
        self._results = []

        for i, combo in enumerate(combinations):
            params = dict(zip(keys, combo))
            try:
                metrics = await self._backtest_fn(params)
                metric_val = metrics.get(self._metric, 0)
                self._results.append({
                    "params": params,
                    "metric_value": metric_val,
                    "metrics": metrics,
                })
                if (i + 1) % 10 == 0:
                    log.info("Grid search progress: %d/%d", i + 1, len(combinations))
            except Exception as e:
                log.error("Grid search: params %s failed: %s", params, e)

        return self._build_summary()

    # ─── Bayesian Optimization (optuna) ───────────────────────────────────

    async def bayesian_search(
        self,
        param_space: dict[str, dict[str, Any]],
        n_trials: int = 50,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Bayesian optimization using optuna.

        Args:
            param_space: Dict of param_name -> {"type": "float"/"int"/"categorical", "low": ..., "high": ..., ...}
            n_trials: Number of trials
            timeout_seconds: Optional timeout

        Returns:
            Dict with best_params, best_metric, and all results
        """
        try:
            import optuna
            optuna.logging.set_verbosity(optuna.logging.WARNING)
        except ImportError:
            log.error("optuna not installed. Install with: pip install optuna")
            return {"error": "optuna not installed"}

        self._results = []

        def objective(trial: Any) -> float:
            params = {}
            for name, space in param_space.items():
                if space["type"] == "float":
                    params[name] = trial.suggest_float(name, space["low"], space["high"], log=space.get("log", False))
                elif space["type"] == "int":
                    params[name] = trial.suggest_int(name, space["low"], space["high"])
                elif space["type"] == "categorical":
                    params[name] = trial.suggest_categorical(name, space["choices"])

            import asyncio
            metrics = asyncio.get_event_loop().run_until_complete(self._backtest_fn(params))
            metric_val = metrics.get(self._metric, 0)

            self._results.append({
                "params": params,
                "metric_value": metric_val,
                "metrics": metrics,
            })

            return metric_val if self._higher_is_better else -metric_val

        study = optuna.create_study(direction="maximize")
        study.optimize(
            objective,
            n_trials=n_trials,
            timeout=timeout_seconds,
            show_progress_bar=False,
        )

        return self._build_summary()

    # ─── Genetic Algorithm ────────────────────────────────────────────────

    async def genetic_search(
        self,
        param_space: dict[str, dict[str, Any]],
        population_size: int = 20,
        generations: int = 10,
        mutation_rate: float = 0.1,
        crossover_rate: float = 0.7,
        elite_pct: float = 0.1,
    ) -> dict[str, Any]:
        """Genetic algorithm optimization.

        Args:
            param_space: Dict of param_name -> {"type": "float"/"int", "low": ..., "high": ...}
            population_size: Size of each generation
            generations: Number of generations
            mutation_rate: Probability of mutation per gene
            crossover_rate: Probability of crossover
            elite_pct: Percentage of top performers to keep

        Returns:
            Dict with best_params, best_metric, and all results
        """
        self._results = []
        elite_count = max(1, int(population_size * elite_pct))

        # Initialize population
        population = [self._random_individual(param_space) for _ in range(population_size)]

        for gen in range(generations):
            # Evaluate fitness
            fitness = []
            for individual in population:
                try:
                    metrics = await self._backtest_fn(individual)
                    metric_val = metrics.get(self._metric, 0)
                    fitness.append(metric_val)
                    self._results.append({
                        "params": individual.copy(),
                        "metric_value": metric_val,
                        "metrics": metrics,
                    })
                except Exception as e:
                    fitness.append(float("-inf") if self._higher_is_better else float("inf"))
                    log.error("GA: evaluation failed: %s", e)

            log.info(
                "GA generation %d/%d: best=%.4f",
                gen + 1, generations,
                max(fitness) if self._higher_is_better else min(fitness),
            )

            # Selection + elitism
            paired = list(zip(fitness, population))
            paired.sort(key=lambda x: x[0], reverse=self._higher_is_better)
            elite = [p for _, p in paired[:elite_count]]

            # Create next generation
            next_gen = list(elite)
            while len(next_gen) < population_size:
                parent1 = self._tournament_select(paired)
                parent2 = self._tournament_select(paired)

                if random.random() < crossover_rate:
                    child = self._crossover(parent1, parent2, param_space)
                else:
                    child = parent1.copy()

                child = self._mutate(child, param_space, mutation_rate)
                next_gen.append(child)

            population = next_gen

        return self._build_summary()

    # ─── GA Helpers ───────────────────────────────────────────────────────

    def _random_individual(self, space: dict[str, dict[str, Any]]) -> dict[str, Any]:
        individual = {}
        for name, s in space.items():
            if s["type"] == "float":
                individual[name] = random.uniform(s["low"], s["high"])
            elif s["type"] == "int":
                individual[name] = random.randint(s["low"], s["high"])
            elif s["type"] == "categorical":
                individual[name] = random.choice(s["choices"])
        return individual

    def _tournament_select(self, paired: list, tournament_size: int = 3) -> dict[str, Any]:
        contestants = random.sample(paired, min(tournament_size, len(paired)))
        winner = max(contestants, key=lambda x: x[0]) if self._higher_is_better else min(contestants, key=lambda x: x[0])
        return winner[1]

    def _crossover(self, p1: dict, p2: dict, space: dict) -> dict[str, Any]:
        child = {}
        for key in p1:
            if random.random() < 0.5:
                child[key] = p1[key]
            else:
                child[key] = p2[key]
        return child

    def _mutate(self, individual: dict, space: dict, rate: float) -> dict[str, Any]:
        for name, s in space.items():
            if random.random() < rate:
                if s["type"] == "float":
                    individual[name] = random.uniform(s["low"], s["high"])
                elif s["type"] == "int":
                    individual[name] = random.randint(s["low"], s["high"])
                elif s["type"] == "categorical":
                    individual[name] = random.choice(s["choices"])
        return individual

    # ─── Summary ──────────────────────────────────────────────────────────

    def _build_summary(self) -> dict[str, Any]:
        if not self._results:
            return {"error": "No results"}

        best = max(self._results, key=lambda r: r["metric_value"]) if self._higher_is_better else min(self._results, key=lambda r: r["metric_value"])

        return {
            "best_params": best["params"],
            "best_metric": best["metric_value"],
            "best_metrics": best["metrics"],
            "total_evaluations": len(self._results),
            "metric_name": self._metric,
        }
