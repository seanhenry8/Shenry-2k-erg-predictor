"""Predict a 2k erg time from three tests and find the weakest one.

Tests:  peak power       highest single stroke, in watts
        1 minute         all-out 1 minute test
        30r20            30 minutes at stroke rate 20

Run it: python rowing_predictor.py                 asks for your three results
        python rowing_predictor.py 730 325m 1:52   peak, 1 minute, 30r20
        python rowing_predictor.py --web           opens the website on this computer

Results can be watts (480w), metres (325m) or a split per 500 m (1:52.0).
index.html runs this same file in the browser, so the website and the
program always give the same answer. Needs only Python 3.8 or newer.
"""
import re
import sys

# ---------------------------------------------------------------- settings
# ratio:  test watts divided by 2k watts for a typical, balanced rower
# weight: how much the test counts toward the 2k prediction (they add up to 1)
TESTS = {
    "peak": {
        "name": "Peak power", "in_text": "peak power",
        "area": "sprint power", "good": "good sprint power",
        "ratio": 2.15,   # 40 college women: 492 W peak against 229 W for 2k
        "weight": 0.10,  # weakest link to 2k in that study
        "seconds": None, "limits": (100, 1500),
        "train": "Short all-out bursts of 7 to 10 strokes from a dead stop with full "
                 "rest, plus strength work such as squats, deadlifts and rows.",
    },
    "one_minute": {
        "name": "1 minute", "in_text": "1 minute",
        "area": "anaerobic power", "good": "good anaerobic power",
        "ratio": 1.53,   # 1.53 in world champions and in juniors, 1.52 in college women
        "weight": 0.40,  # strongest link to 2k of the short tests
        "seconds": 60, "limits": (60, 1100),
        "train": "Hard intervals of 40 seconds to 2 minutes with long rests, once or "
                 "twice a week.",
    },
    "r20": {
        "name": "30r20", "in_text": "30r20",
        "area": "aerobic base", "good": "a good aerobic base",
        "ratio": 0.70,   # coaching rule (another calculator uses 0.685). No study found
        "weight": 0.50,  # judgement: a 2k is mostly aerobic
        "seconds": 1800, "limits": (30, 500),
        "train": "More steady rowing at rate 18 to 20 for 40 minutes or longer, plus "
                 "regular controlled pieces like the 30r20 itself.",
    },
}
CLEAR_GAP = 0.05     # guess: 5% above or below the other two tests counts as clear
BASE_RANGE = 0.025   # guess: likely range is at least 2.5% either side
SPREAD_RANGE = 0.5   # guess: widen it by half of how far the tests disagree


# ------------------------------------------------------------- conversions
def watts_from_pace(seconds_per_metre):
    """Concept2 formula: watts = 2.80 / pace cubed."""
    return 2.80 / seconds_per_metre ** 3


def time_2k(watts):
    return 2000 * (2.80 / watts) ** (1 / 3)


def show_time(seconds, decimals=0):
    total = round(seconds, decimals)
    minutes = int(total // 60)
    width = 3 + decimals if decimals else 2
    return f"{minutes}:{total - 60 * minutes:0{width}.{decimals}f}"


def read_result(text, test):
    """Turn '480w', '325m' or '1:52.0' into watts. Raises ValueError if unclear."""
    info = TESTS[test]
    text = str(text).strip().lower().replace(",", ".")
    split = re.fullmatch(r"(\d):([0-5]?\d(?:\.\d+)?)", text)
    number = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(w|watts|m|metres|meters)?", text)
    if split and info["seconds"]:
        pace = (int(split[1]) * 60 + float(split[2])) / 500
        watts = watts_from_pace(pace) if pace else 0
    elif number:
        value, unit = float(number[1]), (number[2] or "")[:1]
        if not info["seconds"]:
            if unit == "m":
                raise ValueError(f"{info['name']} needs watts, for example 730.")
            unit = "w"
        if not unit:
            raise ValueError(f"{info['name']}: add w for watts or m for metres to {text}.")
        watts = value
        if unit == "m":
            watts = watts_from_pace(info["seconds"] / value) if value else 0
    else:
        example = "480w, 325m or 1:32.0" if info["seconds"] else "730"
        raise ValueError(f"{info['name']}: could not read \"{text}\". Try {example}.")
    low, high = info["limits"]
    if not low <= watts <= high:
        raise ValueError(f"{info['name']}: that works out at {watts:.0f} watts, which "
                         f"looks like a typing mistake. Expected {low} to {high}.")
    return watts


# -------------------------------------------------------------- prediction
def predict(peak, one_minute, r20):
    """All three in watts. Returns a dictionary with the prediction and the verdict."""
    if not peak > one_minute > r20:
        raise ValueError("Peak power should be the highest number of watts, then the "
                         "1 minute, then the 30r20. Please check your results.")
    watts = {"peak": peak, "one_minute": one_minute, "r20": r20}

    # 1. What 2k power does each test point to on its own?
    points_to = {t: watts[t] / TESTS[t]["ratio"] for t in TESTS}

    # 2. Weighted average: the tests that say most about a 2k count most
    def blend(values):
        return sum(values[t] * TESTS[t]["weight"] for t in TESTS)
    watts_2k = blend(points_to)
    seconds = time_2k(watts_2k)

    # 3. Compare each test with the other two, using the same weights
    others = {t: sum(points_to[o] * TESTS[o]["weight"] for o in TESTS if o != t)
              / sum(TESTS[o]["weight"] for o in TESTS if o != t) for t in TESTS}
    gap = {t: points_to[t] / others[t] - 1 for t in TESTS}
    weakest = min(points_to, key=points_to.get)
    strongest = max(points_to, key=points_to.get)

    # 4. How much faster would the 2k be if the weakest test caught up?
    improved = time_2k(blend({**points_to, weakest: others[weakest]}))

    # 5. The more the tests disagree, the wider the likely range
    spread = sum(TESTS[t]["weight"] * abs(time_2k(points_to[t]) / seconds - 1)
                 for t in TESTS)
    half = BASE_RANGE + SPREAD_RANGE * spread
    headline, explanation = describe(weakest, strongest, gap)
    return {
        "time": show_time(seconds), "split": show_time(seconds / 4, 1),
        "watts": round(watts_2k),
        "fast": show_time(seconds * (1 - half)), "slow": show_time(seconds * (1 + half)),
        "weakest": weakest, "strongest": strongest,
        "clear": gap[weakest] <= -CLEAR_GAP,
        "headline": headline, "explanation": explanation,
        "train": TESTS[weakest]["train"],
        "gain_seconds": round(seconds - improved, 1), "improved": show_time(improved),
        "tests": [{
            "id": t, "name": TESTS[t]["name"], "area": TESTS[t]["area"],
            "watts": round(watts[t]), "points_to_watts": round(points_to[t]),
            "points_to_time": show_time(time_2k(points_to[t])),
            "gap_percent": round(100 * gap[t], 1),
            "weight_percent": round(100 * TESTS[t]["weight"]),
        } for t in TESTS],
    }


def describe(weakest, strongest, gap):
    """Put the weakest area into words."""
    weak, strong = TESTS[weakest], TESTS[strongest]
    if gap[weakest] > -CLEAR_GAP:
        if gap[strongest] >= CLEAR_GAP:
            return (f"No clear weakness, and your {strong['area']} stands out",
                    f"Your {strong['in_text']} is {gap[strongest]:.0%} above the level of your "
                    f"other two tests. The lowest of the three is your {weak['in_text']}, "
                    f"but not by enough to call it a weakness.")
        return ("Your three tests are well balanced",
                f"They all point to about the same 2k. The lowest is your {weak['in_text']}, "
                f"but the gap is too small to mean much.")
    text = (f"Your {weak['in_text']} is {-gap[weakest]:.0%} below the level of your other two "
            f"tests, which points to {'a weaker' if weakest == 'r20' else 'lower'} {weak['area']}.")
    if gap[strongest] >= CLEAR_GAP:
        text = f"Your {strong['in_text']} is strong, so you have {strong['good']}. " + text
    return f"Your weakest area is {weak['area']}", text


# ----------------------------------------------------- ways to run the program
def predict_from_text(peak, one_minute, r20):
    """Used by the website and the command line."""
    return predict(read_result(peak, "peak"), read_result(one_minute, "one_minute"),
                   read_result(r20, "r20"))


def print_report(r):
    print(f"\nPredicted 2k: {r['time']}  ({r['split']} /500m, {r['watts']} watts)")
    print(f"Likely range: {r['fast']} to {r['slow']}\n")
    print(f"{'Test':<12}{'Watts':>6}{'Points to 2k':>14}{'Counts for':>12}")
    for t in r["tests"]:
        print(f"{t['name']:<12}{t['watts']:>6}{t['points_to_time']:>14}"
              f"{t['weight_percent']:>11}%")
    print(f"\n{r['headline']}.\n{r['explanation']}\n")
    print(f"To raise it: {r['train']}")
    if r["clear"]:
        print(f"If it matched your other two tests, your 2k would be about {r['improved']}.")


def open_website(port=8000):
    import functools
    import http.server
    import pathlib
    import webbrowser
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(pathlib.Path(__file__).resolve().parent))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        address = f"http://localhost:{port}/"
        print(f"Website running at {address}  Press Ctrl+C to stop.")
        webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main(args):
    if args == ["--web"]:
        return open_website()
    if args and len(args) != 3:
        return print(__doc__)
    if not args:
        args = [input("Peak power, highest stroke in watts (example 730): "),
                input("1 minute test, as 480w, 325m or a split like 1:32.0: "),
                input("30r20, as 250w, 8030m or a split like 1:52.0: ")]
    try:
        print_report(predict_from_text(*args))
    except ValueError as problem:
        sys.exit(str(problem))


if __name__ == "__main__":
    main(sys.argv[1:])
