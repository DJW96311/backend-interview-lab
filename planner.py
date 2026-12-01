"""Build a prospective plan from the latest answer, available time and manual dates."""

import math
from collections import defaultdict
from dataclasses import dataclass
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


@dataclass(frozen=True)
class PredictionPractice:
    due: date
    expires: date
    answered_correctly: bool
    reason: str


def prediction_practice(checks, attempts, today):
    latest_grade = {}
    # Newest first, including formal scores retained on the calendar after forgetting.
    for attempt in attempts:
        latest_grade.setdefault(attempt["lesson_id"], attempt["created_at"])
    practice = {}
    for key, check in checks.items():
        stamp = check["created_at"]
        observed = date.fromisoformat(stamp[:10])
        expires = observed + 7 * DAY
        if latest_grade.get(key, "") >= stamp or not observed <= today <= expires:
            continue
        if not check["correct"]:
            reason = "的预测还没改对，隔天再沿着图找出从哪一步开始和预期不同。"
        elif check.get("had_error"):
            reason = "先猜错、后来改对了，隔两天再独立解释一次原因。"
        elif check.get("used_help"):
            reason = "借助讲解或提示选对了，隔两天再自己预测，并说出理由。"
        elif check.get("confidence") == "unsure":
            reason = "选对了，但当时标了不确定。隔两天再说一次理由，确认是哪条条件决定了结果。"
        else:
            continue
        practice[key] = PredictionPractice(
            due=observed + (2 if check["correct"] else 1) * DAY,
            expires=expires,
            answered_correctly=check["correct"],
            reason=f"{observed.month} 月 {observed.day} 日" + reason,
        )
    return practice


def make_plan(lessons, progress, attempts, overrides, settings, today, checks=None):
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
    practice = {
        key: item
        for key, item in prediction_practice(checks or {}, attempts, today).items()
        if key in lessons and key not in overrides
    }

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
    last_practice = None

    def assign(key, reason, manual=False, classroom=False):
        nonlocal spent, new_count
        is_new = key not in progress and not classroom
        minutes = new_minutes if is_new else review_minutes
        if classroom:
            minutes = practice_minutes
        row = {
            "lesson_id": key,
            "date": day.isoformat(),
            "kind": "new" if is_new else "review",
            "minutes": minutes,
            "reason": reason,
            "manual": manual,
        }
        if classroom:
            row["basis"] = "prediction"
        plan.append(row)
        spent += minutes
        new_count += int(is_new)
        practice.pop(key, None)

    while new or review or fixed:
        capacity = settings[
            "weekend_minutes" if day.weekday() >= 5 else "weekday_minutes"
        ]
        new_minutes, review_minutes = min(30, capacity), min(15, capacity)
        practice_minutes = min(10, capacity)
        practice = {key: item for key, item in practice.items() if day <= item.expires}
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
        # On tight days alternate with new material when both cannot fit.
        reserve_new = (
            next_new <= day
            and any(key not in practice for key in new)
            and last_practice == day - DAY
            and spent + practice_minutes + new_minutes > capacity
        )
        if practice and not reserve_new and spent + practice_minutes <= capacity:
            ready = (key for key, item in practice.items() if item.due <= day)
            key = min(
                ready,
                key=lambda k: (practice[k].answered_correctly, practice[k].due, k),
                default=None,
            )
            if key is not None:
                item = practice[key]
                reason = item.reason
                if item.due < day:
                    reason += f" 原定 {item.due}，按可用时间顺延。"
                (new if key not in progress else review).remove(key)
                assign(key, reason, classroom=True)
                last_practice = day
        if new and next_new <= day:
            while (
                new and new_count < daily_new_limit and spent + new_minutes <= capacity
            ):
                key = next((key for key in new if key not in practice), None)
                if key is None:
                    break
                new.remove(key)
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
        if practice:
            candidates.append(min(item.due for item in practice.values()))
        if fixed:
            candidates.append(min(fixed))
        if candidates:
            day = max(day + DAY, min(candidates))
    return plan
