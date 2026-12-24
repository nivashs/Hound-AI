out: everyone/cs102_lecture02_big_o.pdf
masthead: CS102 Data Structures | Lecture 2 · Week 2
title: Lecture 2: Algorithm Analysis and Big-O
meta: Lecturer: Dr. Amara Osei · Monday and Thursday of Week 2

## Learning outcomes

By the end of this lecture you should be able to:

1. Explain why we count steps instead of measuring seconds.
2. Work out the Big-O running time of a piece of Python code.
3. Put the common growth rates in order, from fastest to slowest.
4. Tell the difference between worst-case, average-case and amortised cost.
5. State the space an algorithm uses, not only its time.

## 1. Why not just use a stopwatch?

The time a program takes depends on the computer, the Python version and whatever else is running. Two people timing the same code get different answers. What we want to know is how the work **grows** when the input grows. If the input doubles, does the work stay the same, double, or become four times as large?

Big-O notation answers that question. We count the basic steps as a function of the input size n, then keep only the part that matters when n is large.

## 2. The common growth rates

| Big-O | Name | Rough steps for n = 1,000 | Example |
|---|---|---|---|
| O(1) | Constant | 1 | Read `items[5]` from a Python list |
| O(log n) | Logarithmic | 10 | Binary search in a sorted list |
| O(n) | Linear | 1,000 | Find the largest value in a list |
| O(n log n) | Linearithmic | 10,000 | Python's built-in `sorted` |
| O(n²) | Quadratic | 1,000,000 | Compare every pair of items |
| O(2ⁿ) | Exponential | More than 10³⁰⁰ | Try every subset of the items |

The gap between rows is what matters. A quadratic algorithm that feels instant on 100 items can take minutes on 100,000.

## 3. Four rules for working out Big-O

**Rule 1: drop constant factors.** A loop that does three things per item takes 3n steps. We write O(n), because tripling the work per item does not change how it grows.

**Rule 2: keep only the largest term.** If the total is n² + 5n + 20, we write O(n²). When n is 1,000, the n² part is about 200 times larger than the rest put together.

**Rule 3: add blocks that run one after the other.** Two separate loops over the list take n + n steps, which is still O(n).

**Rule 4: multiply blocks that are nested.** A loop inside a loop, each running n times, takes n × n steps, which is O(n²).

> Watch for loops that multiply or divide the counter. A loop that halves n each time runs about log₂ n times, not n times.

## 4. Worked examples

### 4.1 One loop

```
def total(items):
    result = 0
    for x in items:
        result += x
    return result
```

The body runs once for each item, so this is **O(n)** time. It uses one extra variable whatever the size of the list, so it needs **O(1)** extra space.

### 4.2 A loop inside a loop

```
def has_duplicate(items):
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i] == items[j]:
                return True
    return False
```

The inner loop gets shorter each time. The total number of comparisons is (n − 1) + (n − 2) + … + 1, which equals n(n − 1) / 2. The largest term is n², so this is **O(n²)** in the worst case.

A set does the same job faster, by remembering what it has seen:

```
def has_duplicate_fast(items):
    seen = set()
    for x in items:
        if x in seen:
            return True
        seen.add(x)
    return False
```

Looking up a value in a set takes O(1) on average, so the whole function is O(n) on average. The price is O(n) extra space for the set. Trading space for time like this is one of the most useful ideas in the course.

### 4.3 Halving the problem

```
def binary_search(items, target):
    low, high = 0, len(items) - 1
    while low <= high:
        middle = (low + high) // 2
        if items[middle] == target:
            return middle
        if items[middle] < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1
```

The list must be sorted. Each comparison throws away half of what is left, so a list of 1,000 items needs at most 10 comparisons, and a list of 1,000,000 needs at most 20. That is **O(log n)**.

## 5. Best, worst and average case

Searching an unsorted list for a value might find it first (best case, O(1)) or last (worst case, O(n)). Unless a question says otherwise, give the **worst case**, because it is a promise that always holds.

## 6. Amortised cost

Adding to the end of a Python list is usually one step. Now and then the list runs out of room, and Python copies everything into a bigger block, which takes n steps. The copies become rarer as the list grows, so the average cost over many appends stays constant. We say that `append` is **O(1) amortised**.

## 7. Costs of common Python operations

| Operation | List | Set or dictionary |
|---|---|---|
| Read by position, `items[i]` | O(1) | Not available |
| Add at the end, `append` | O(1) amortised | O(1) average for `add` |
| Insert at the front, `insert(0, x)` | O(n) | Not available |
| Remove from the front, `pop(0)` | O(n) | Not available |
| Test membership, `x in items` | O(n) | O(1) average |
| Sort | O(n log n) | Not available |

## 8. Common mistakes

- **Counting lines instead of steps.** One line can hide a loop. `x in items` is a single line, but it takes O(n) for a list.
- **Calling every pair of loops quadratic.** Two loops one after the other are O(n). Only nested loops multiply.
- **Forgetting the inner call.** Calling an O(n) function inside a loop of n steps gives O(n²).
- **Keeping constants.** O(2n) and O(n + 10) are both written O(n).

## 9. Summary

Count how the work grows, drop constants and smaller terms, add blocks in sequence and multiply nested ones. Say whether you mean the worst case, the average or an amortised cost, and remember that memory counts too.

## 10. Practice questions (not assessed)

1. What is the running time of three separate loops over the same list?
2. A loop starts at n and divides the counter by 3 until it reaches 0. What is its running time?
3. Rewrite a function that uses `x in items` inside a loop so that it runs in O(n) on average.
4. An algorithm takes n² / 2 + 100n steps. For which values of n is the 100n part larger?

**Next:** Lecture 3 looks inside Python lists and arrays. Lab Worksheet 1 practises the four rules.
