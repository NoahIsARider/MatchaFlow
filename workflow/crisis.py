"""Deterministic project planning under scope, funding and staffing shocks."""

from dataclasses import asdict, dataclass, replace
from graphlib import TopologicalSorter


@dataclass(frozen=True)
class WorkPackage:
    id: str
    days: int
    cost: int
    dependencies: tuple[str, ...] = ()
    optional: bool = False


def _positive_int(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value


def _package(item):
    task_id = item["id"]
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("task IDs must be nonempty strings")
    dependencies = item.get("dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
        raise ValueError(f"{task_id} dependencies must be a list of IDs")
    optional = item.get("optional", False)
    if type(optional) is not bool:
        raise ValueError(f"{task_id} optional must be boolean")
    return WorkPackage(
        task_id, _positive_int(item["days"], "days"),
        _positive_int(item["cost"], "cost", 0), tuple(dependencies), optional,
    )


def _add_task(tasks, task):
    if task.id in tasks:
        raise ValueError(f"duplicate task {task.id}")
    tasks[task.id] = task


def _order(tasks):
    for task in tasks.values():
        if unknown := set(task.dependencies) - tasks.keys():
            raise ValueError(f"{task.id} has unknown prerequisites: {sorted(unknown)}")
    return list(TopologicalSorter({key: task.dependencies for key, task in tasks.items()}).static_order())


def _estimate(tasks, workers, prioritized):
    order = _order(tasks)
    children = {key: [] for key in order}
    for key in order:
        for parent in tasks[key].dependencies:
            children[parent].append(key)
    remaining = {}
    for key in reversed(order):
        remaining[key] = tasks[key].days + max((remaining[child] for child in children[key]), default=0)
    critical_path = []
    if order:
        roots = [key for key in order if not tasks[key].dependencies]
        key = max(roots, key=remaining.__getitem__)
        while True:
            critical_path.append(key)
            if not children[key]:
                break
            key = max(children[key], key=remaining.__getitem__)

    # Schedule ready WBS packages at the earliest feasible time on identical workers.
    availability = [0] * workers
    scheduled = {}
    unassigned = set(order)
    while unassigned:
        ready = [key for key in order if key in unassigned
                 and all(dep in scheduled for dep in tasks[key].dependencies)]
        worker = min(range(workers), key=availability.__getitem__)

        def ranking(key):
            start = max([availability[worker]] + [scheduled[dep]["end"] for dep in tasks[key].dependencies])
            return (start, -remaining[key], key) if prioritized else (start, key)

        key = min(ready, key=ranking)
        start = ranking(key)[0]
        end = start + tasks[key].days
        availability[worker] = end
        scheduled[key] = {**asdict(tasks[key]), "worker": worker + 1, "start": start, "end": end}
        unassigned.remove(key)

    return {
        "critical_path": critical_path,
        "critical_path_days": sum(tasks[key].days for key in critical_path),
        "finish_day": max(availability),
        "cost": sum(task.cost for task in tasks.values()),
        "schedule": list(scheduled.values()),
    }


def compare_interventions(config):
    """Replay the same shocks and compare two interventions from a common baseline."""
    budget = _positive_int(config["budget"], "budget", 0)
    deadline = _positive_int(config["deadline"], "deadline")
    workers = _positive_int(config["workers"], "workers")
    tasks = {}
    for item in config["tasks"]:
        _add_task(tasks, _package(item))
    if not tasks:
        raise ValueError("at least one work package required")
    baseline = _estimate(tasks, workers, prioritized=False)
    for shock in config["events"]:
        kind = shock["type"]
        if kind == "scope_change":
            _add_task(tasks, _package(shock["task"]))
        elif kind == "budget_cut":
            budget = _positive_int(budget - _positive_int(shock["amount"], "amount"), "remaining budget", 0)
        elif kind == "delay":
            task = tasks[shock["task_id"]]
            tasks[task.id] = replace(task, days=task.days + _positive_int(shock["days"], "delay days"))
        elif kind == "team_exit":
            workers = _positive_int(workers - _positive_int(shock.get("count", 1), "count"), "remaining workers")
        else:
            raise ValueError(f"unknown crisis type: {kind}")

    committed = _estimate(tasks, workers, prioritized=False)
    replanned = dict(tasks)
    deferred = []
    cost = committed["cost"]
    while cost > budget:
        prerequisites = {dep for task in replanned.values() for dep in task.dependencies}
        removable = [task for task in replanned.values() if task.optional and task.id not in prerequisites]
        if not removable:
            break
        candidate = min(removable, key=lambda task: (-task.cost, task.id))
        deferred.append(candidate.id)
        cost -= candidate.cost
        del replanned[candidate.id]

    estimates = {
        "maintain_commitments": {**committed, "deferred": []},
        "replan": {**_estimate(replanned, workers, prioritized=True), "deferred": deferred},
    }
    for estimate in estimates.values():
        estimate["budget_overrun"] = max(0, estimate["cost"] - budget)
        estimate["days_late"] = max(0, estimate["finish_day"] - deadline)
    return {
        "baseline": baseline,
        "post_crisis": {"budget": budget, "deadline": deadline, "workers": workers},
        "events": config["events"],
        "strategies": estimates,
    }
