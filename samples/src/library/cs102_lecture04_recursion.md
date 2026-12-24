out: everyone/cs102_lecture04_recursion.pdf
masthead: CS102 Data Structures | Lecture 4 · Week 4
title: Lecture 4: Recursion
meta: Lecturer: Dr. Amara Osei · Monday and Thursday of Week 4

## Learning outcomes

By the end of this lecture you should be able to:

1. Identify the base case and the recursive case of a function.
2. Trace a recursive function by drawing the call stack.
3. State the time and the space a recursive function uses.
4. Decide when recursion is the right tool, and when a loop is better.

## 1. What is recursion?

A **recursive** function solves a problem by calling itself on a smaller version of the same problem. Every recursive function has two parts:

- The **base case** is small enough to answer directly. It stops the recursion.
- The **recursive case** makes the problem smaller, calls the function again and uses the result.

```
def sum_to(n):
    if n == 0:                  # base case
        return 0
    return n + sum_to(n - 1)    # recursive case
```

To write one, ask two questions. What is the smallest input, and what is its answer? If I already had the answer for a slightly smaller input, how would I finish the job?

## 2. The call stack

Each call waits for the one it made. Python keeps the waiting calls on the **call stack**, with one **frame** for each call. This is what happens for `sum_to(3)`:

```
sum_to(3)
  3 + sum_to(2)
      2 + sum_to(1)
          1 + sum_to(0)
              returns 0        <- base case reached, the stack is at its deepest
          returns 1 + 0 = 1
      returns 2 + 1 = 3
  returns 3 + 3 = 6
```

The calls go down until the base case, then the answers come back up. When you trace a function by hand, write the calls down first and fill in the results from the bottom.

> In an exam, draw the stack even if you can see the answer. Marks are given for the trace, and it shows where a mistake crept in.

## 3. How much does it cost?

`sum_to(n)` makes n + 1 calls and does a constant amount of work in each, so it takes **O(n) time**. All of those calls are on the stack at the deepest point, so it also uses **O(n) space**. A loop that does the same job uses O(1) space.

Python stops a program that goes about 1,000 calls deep and raises `RecursionError`. This protects the computer from a function that never reaches its base case.

## 4. When one call becomes two

```
def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)
```

This function is correct but very slow, because it solves the same small problems again and again. `fib(30)` makes about 2.7 million calls. The number of calls grows exponentially.

Remembering answers fixes it. This is called **memoisation**:

```
def fib_memo(n, known=None):
    if known is None:
        known = {}
    if n < 2:
        return n
    if n not in known:
        known[n] = fib_memo(n - 1, known) + fib_memo(n - 2, known)
    return known[n]
```

Each value is now worked out once, so the time drops to O(n).

## 5. Making the problem much smaller

Recursion is at its best when each call cuts the problem down sharply. To calculate a power, we can halve the exponent instead of reducing it by one:

```
def power(base, exponent):
    if exponent == 0:
        return 1
    half = power(base, exponent // 2)
    if exponent % 2 == 0:
        return half * half
    return half * half * base
```

This needs only about log₂ n calls, so it is **O(log n)**. Note that `half` is stored. Writing `power(base, exponent // 2) * power(base, exponent // 2)` would make two calls each time and lose the advantage.

## 6. Recursion or a loop?

| Use recursion when | Use a loop when |
|---|---|
| The data is recursive, such as a tree or a folder inside a folder | You are walking along a list from start to end |
| The problem splits into smaller copies of itself | The recursion would be thousands of calls deep |
| The recursive version is much easier to read | Memory matters |

## 7. Common mistakes

- **No base case, or one that is never reached.** `sum_to(-1)` never gets to 0 and ends in `RecursionError`.
- **Forgetting `return`.** Without it, the function works out the answer and throws it away. The caller receives `None`.
- **Not making the problem smaller.** Calling `sum_to(n)` inside `sum_to(n)` runs forever.
- **Using a list as a default value for remembered answers.** The same list is shared by every call. Use `None`, as in section 4.

## 8. Summary

Start with the base case, make the problem smaller, and trust the smaller call to do its job. Count both the calls and the depth of the stack. If the same call happens more than once, remember its answer.

## 9. Practice questions (not assessed)

1. Write a recursive function that counts how many times a value appears in a list.
2. Draw the call stack for `power(2, 5)`. How many calls are made?
3. Write a recursive function that reverses a string. What is its base case?
4. Why does `fib(n)` use only O(n) space, even though it makes an exponential number of calls?

**Next:** Lecture 5 introduces linked lists, which are recursive structures. Assignment 1 (Recursion) is released this week and is due on Friday 5 March at 23:59.
