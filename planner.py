"""Build a prospective plan from the latest answer, available time and manual dates."""

import math
from collections import defaultdict
from datetime import date, timedelta

SCORES = ("暂不掌握", "需要提示", "能解释", "能迁移")
DAY = timedelta(days=1)


def learning_progress(attempts):
    """One day's final answer counts toward spaced mastery only once."""
    by_lesson = defaultdict(list)
    for attempt in attempts:  # newest first
        by_lesson[attempt["lesson_id"]].append(attempt)
    progress = {}
    for key, history in by_lesson.items():
        last = history[0]
        daily = {}
        for attempt in history:
            daily.setdefault(attempt["created_at"][:10], attempt)
        streak = 0
        prompts = set()
        for observation in daily.values():
            if observation["score"] < 2:
                break
            streak += 1
            if observation["prompt"]:
                prompts.add(observation["prompt"].strip())
        score = last["score"]
        mastered = score == 3 and streak >= 2 and len(prompts) >= 2
        interval = (1, 1, 3, 7)[score]
        if mastered:
            interval = 14 if streak == 2 else 28
        due = date.fromisoformat(last["created_at"][:10]) + interval * DAY
        progress[key] = {
            "score": score,
            "attempt_count": len(history),
            "stage": "mastered" if mastered else "review" if score >= 2 else "learning",
            "due_date": due.isoformat(),
            "interval_days": interval,
        }
    return progress


def make_plan(lessons, progress, attempts, overrides, settings, today):
    """Plan the next exposure of every lesson. Future scores are unknown."""
    new = [key for key in lessons if key not in progress and key not in overrides]
    review = sorted(
        (key for key in lessons if key in progress and key not in overrides),
        key=lambda key: (progress[key]["due_date"], progress[key]["score"]),
    )
    fixed = defaultdict(list)
    for key, value in overrides.items():
        if key in lessons:
            fixed[max(today, date.fromisoformat(value))].append(key)

    first_dates = {
        a["lesson_id"]: date.fromisoformat(a["created_at"][:10]) for a in attempts
    }
    today_done = {
        a["lesson_id"] for a in attempts if a["created_at"][:10] == today.isoformat()
    }
    today_new = sum(first_dates[k] == today for k in today_done)
    goal = date.fromisoformat(settings["goal_date"]) if settings["goal_date"] else None
    available_days = max(1, (goal - today).days + 1) if goal else 1
    gap = min(2, max(1, available_days // max(len(new), 1))) if goal else 2
    daily_new_limit = max(1, math.ceil(len(new) / available_days)) if goal else 1
    last_new = max(first_dates.values(), default=today - 2 * DAY)
    next_new = max(today, last_new + gap * DAY)
    if goal and today_new < daily_new_limit and gap == 1:
        next_new = today
    plan = []
    day = today

    def assign(key, reason, manual=False):
        nonlocal spent, new_count
        is_new = key not in progress
        minutes = new_minutes if is_new else review_minutes
        plan.append(
            {
                "lesson_id": key,
                "date": day.isoformat(),
                "kind": "new" if is_new else "review",
                "minutes": minutes,
                "reason": reason,
                "manual": manual,
            }
        )
        spent += minutes
        new_count += int(is_new)

    while new or review or fixed:
        capacity = settings[
            "weekend_minutes" if day.weekday() >= 5 else "weekday_minutes"
        ]
        new_minutes, review_minutes = min(30, capacity), min(15, capacity)
        spent = 0
        new_count = 0
        if day == today:
            spent = (
                today_new * new_minutes + (len(today_done) - today_new) * review_minutes
            )
            new_count = today_new

        for key in fixed.pop(day, []):
            reason = "按你指定的日期安排"
            if overrides[key] < day.isoformat():
                reason = f"手动计划原定 {overrides[key]}，已顺延至今天"
            assign(key, reason, True)

        while (
            review
            and progress[review[0]]["due_date"] <= day.isoformat()
            and spent + review_minutes <= capacity
        ):
            key = review.pop(0)
            record = progress[key]
            reason = (
                f"上次{SCORES[record['score']]}，间隔 {record['interval_days']} 天复习"
            )
            if record["due_date"] < day.isoformat():
                reason += f"；原定 {record['due_date']}，按可用时间顺延"
            assign(key, reason)
        if new and next_new <= day:
            while (
                new and new_count < daily_new_limit and spent + new_minutes <= capacity
            ):
                key = new.pop(0)
                reason = (
                    "按课程先修顺序学习，留出隔天复述的时间"
                    if gap == 2
                    else "根据目标日期和每日可用时间安排新课"
                )
                assign(key, reason)
        if new and new_count:
            next_new = max(next_new, day + gap * DAY)
        # With only future work left, jump directly to the next possible date.
        candidates = []
        if new:
            candidates.append(next_new)
        if review:
            candidates.append(date.fromisoformat(progress[review[0]]["due_date"]))
        if fixed:
            candidates.append(min(fixed))
        if candidates:
            day = max(day + DAY, min(candidates))
    return plan
