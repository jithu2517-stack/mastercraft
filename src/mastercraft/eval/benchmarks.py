HUMANEVAL_LITE = [
    {
        "task_id": "HumanEval/0",
        "prompt": "from typing import List\n\n\ndef has_close_elements(numbers: List[float], threshold: float) -> bool:\n    \"\"\" Check if in given list of numbers, are any two numbers closer to each other than given threshold.\n    >>> has_close_elements([1.0, 2.0, 3.0], 0.5)\n    False\n    >>> has_close_elements([1.0, 2.8, 3.0, 4.0, 5.0, 2.0], 0.3)\n    True\n    \"\"\"\n",
        "entry_point": "has_close_elements",
        "canonical_solution": "    for idx, elem in enumerate(numbers):\n        for idx2, elem2 in enumerate(numbers):\n            if idx != idx2:\n                distance = abs(elem - elem2)\n                if distance < threshold:\n                    return True\n    return False\n",
        "test": "def check(candidate):\n    import math\n    assert candidate([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.3) == True\n    assert candidate([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.05) == False\n    assert candidate([1.0, 2.0, 5.9, 4.0, 5.0], 0.95) == True\n    assert candidate([1.0, 2.0, 5.9, 4.0, 5.0], 0.8) == False\n    assert candidate([1.0, 2.0, 3.0, 4.0, 5.0, 2.0], 0.1) == True\n    assert candidate([1.1, 2.2, 3.1, 4.1, 5.1], 1.0) == True\n    assert candidate([1.0, 2.0, 3.0, 4.0, 5.0], 2.0) == True\n    assert candidate([], 1.0) == False\n",
    },
    {
        "task_id": "HumanEval/1",
        "prompt": "from typing import List\n\n\ndef separate_paren_groups(paren_string: str) -> List[str]:\n    \"\"\" Input to this function is a string containing multiple groups of nested parentheses. Your goal is to\n    separate those groups into separate strings and return the list of those.\n    Separate groups are balanced (each one has an equal number of opening and closing parentheses) and\n    non-balanced ones are not nested inside other groups.\n    Remove any spaces from the input string.\n    >>> separate_paren_groups('( ) (( )) (( )( ))')\n    ['()', '(())', '(()())']\n    \"\"\"\n",
        "entry_point": "separate_paren_groups",
        "canonical_solution": "    result = []\n    current_string = []\n    current_depth = 0\n    for c in paren_string.replace(' ', ''):\n        if c == '(':\n            current_depth += 1\n            current_string.append(c)\n        elif c == ')':\n            current_depth -= 1\n            current_string.append(c)\n            if current_depth == 0:\n                result.append(''.join(current_string))\n                current_string = []\n    return result\n",
        "test": "def check(candidate):\n    assert candidate('()') == ['()']\n    assert candidate('(()())') == ['(()())']\n    assert candidate('((()))') == ['((()))']\n    assert candidate('() (()) ((()))') == ['()', '(())', '((()))']\n    assert candidate('( ) (( )) (( )( ))') == ['()', '(())', '(()())']\n    assert candidate('   (   )   ') == ['()']\n",
    },
    {
        "task_id": "HumanEval/2",
        "prompt": "from typing import List\n\n\ndef truncate_number(number: float) -> float:\n    \"\"\" Given a positive floating point number, it can be decomposed into\n    an integer part (largest integer smaller than given number) and decimals\n    (leftover part always smaller than 1).\n    Return the decimal part of the number.\n    >>> truncate_number(3.5)\n    0.5\n    \"\"\"\n",
        "entry_point": "truncate_number",
        "canonical_solution": "    return number - int(number)\n",
        "test": "def check(candidate):\n    import math\n    assert math.isclose(candidate(3.5), 0.5, rel_tol=1e-9)\n    assert math.isclose(candidate(0.0), 0.0, rel_tol=1e-9)\n    assert math.isclose(candidate(1.0), 0.0, rel_tol=1e-9)\n    assert math.isclose(candidate(3.14159), 0.14159, rel_tol=1e-9)\n    assert math.isclose(candidate(100.99), 0.99, rel_tol=1e-9)\n",
    },
    {
        "task_id": "HumanEval/3",
        "prompt": "from typing import List\n\n\ndef mean_absolute_deviation(numbers: List[float]) -> float:\n    \"\"\" For a given list of input numbers, calculate Mean Absolute Deviation\n    around the mean of this dataset.\n    Mean Absolute Deviation is the average absolute difference between each\n    element and the centerpoint (mean of the dataset).\n    >>> mean_absolute_deviation([1.0, 2.0, 3.0, 4.0])\n    1.0\n    \"\"\"\n",
        "entry_point": "mean_absolute_deviation",
        "canonical_solution": "    mean = sum(numbers) / len(numbers)\n    return sum(abs(x - mean) for x in numbers) / len(numbers)\n",
        "test": "def check(candidate):\n    import math\n    assert math.isclose(candidate([1.0, 2.0, 3.0]), 0.6666666666666666, rel_tol=1e-9)\n    assert math.isclose(candidate([1.0, 2.0, 3.0, 4.0]), 1.0, rel_tol=1e-9)\n    assert math.isclose(candidate([1.0, 2.0, 3.0, 4.0, 5.0]), 1.2, rel_tol=1e-9)\n    assert math.isclose(candidate([5.0, 1.0, 0.0, 3.0]), 1.75, rel_tol=1e-9)\n",
    },
    {
        "task_id": "HumanEval/4",
        "prompt": "from typing import List\n\n\ndef filter_by_substring(strings: List[str], substring: str) -> List[str]:\n    \"\"\" Filter an input list of strings only for ones that contain given substring.\n    >>> filter_by_substring([], 'a')\n    []\n    >>> filter_by_substring(['abc', 'bac', 'ab'], 'ab')\n    ['abc', 'ab']\n    \"\"\"\n",
        "entry_point": "filter_by_substring",
        "canonical_solution": "    return [s for s in strings if substring in s]\n",
        "test": "def check(candidate):\n    assert candidate([], 'a') == []\n    assert candidate(['abc', 'bac', 'ab'], 'ab') == ['abc', 'ab']\n    assert candidate(['abc', 'bac', 'ab'], 'c') == ['abc', 'bac']\n    assert candidate(['hello', 'world', 'hold'], 'ol') == ['hold']\n    assert candidate(['test', 'testing', 'tester'], 'test') == ['test', 'testing', 'tester']\n",
    },
]


WEB_BENCHMARKS = [
    {
        "task_id": "web/dashboard",
        "description": "Build a responsive analytics dashboard card with loading, error, empty states",
        "prompt": "Build a React component for an analytics dashboard card that shows a metric (title, value, percentage change). Include loading skeleton, error state with retry, and empty state.",
        "required_elements": ["skeleton", "error", "retry", "empty", "title", "value", "change"],
        "required_css": ["responsive", "grid", "flexbox", "hover", "transition"],
        "category": "component",
    },
    {
        "task_id": "web/form",
        "description": "Build an accessible multi-step form with validation",
        "prompt": "Build a multi-step form component with 3 steps. Include real-time validation per field, accessible error messages, keyboard navigation, and a progress indicator.",
        "required_elements": ["form", "input", "error", "progress", "button", "label"],
        "required_css": ["focus", "aria", "role", "validation", "responsive"],
        "category": "form",
    },
    {
        "task_id": "web/navbar",
        "description": "Build a responsive navbar with mobile hamburger menu",
        "prompt": "Build a responsive navigation bar component. Desktop: horizontal links. Mobile: hamburger toggle to slide-out menu. Include active state highlighting and dropdown support.",
        "required_elements": ["nav", "ul", "button", "aria-label", "hamburger"],
        "required_css": ["mobile", "desktop", "transition", "overlay", "@media"],
        "category": "navigation",
    },
]


CONTENT_BENCHMARKS = [
    {
        "task_id": "content/announcement",
        "description": "Write a product launch announcement",
        "prompt": "Write a product launch announcement for a new AI-powered code review tool. Target audience: engineering leads.",
        "quality_metrics": ["specific_claims", "no_ai_cliches", "concrete_examples", "clear_audience"],
        "forbidden": ["delve", "game-changing", "revolutionary", "in today's world", "furthermore"],
        "category": "marketing",
    },
    {
        "task_id": "content/technical",
        "description": "Write a technical architecture decision record",
        "prompt": "Write an Architecture Decision Record (ADR) for choosing PostgreSQL over MongoDB for a new billing system.",
        "quality_metrics": ["tradeoffs", "alternatives_considered", "concrete_reasoning", "actionable"],
        "forbidden": ["robust", "scalable", "cutting-edge", "state-of-the-art", "holistic"],
        "category": "technical_writing",
    },
]
