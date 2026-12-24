out: teachers-only/cs101_lab4_answers.pdf
masthead: CS101 Introduction to Programming | Staff only
ref: JUNIPER-4
title: CS101 Lab Worksheet 4: Answers
meta: Prepared by Dr. Priya Nair · 15 marks · For lab tutors

## Question 1 (2 marks)

A parameter is the name in the definition. An argument is the value passed in a call. In `def area(width)` and `area(4)`, `width` is the parameter and 4 is the argument. One mark for the explanation, one for the example.

## Question 2 (3 marks)

**The program prints 20, then 25.**

The first call returns 25, but nothing stores it, so the outer `x` is still 20. The second call stores the returned value in `x`, so 25 is printed. Give 1 mark for each number and 1 for explaining that the `x` inside the function is local.

## Question 3 (3 marks)

`add_tax` prints the result but returns `None`. Adding two `None` values raises the `TypeError`. The fix is to return the value:

```
def add_tax(price):
    return price * 1.09
```

Two marks for the explanation, one for the fix.

## Question 4 (4 marks)

```
def count_vowels(text):
    count = 0
    for ch in text.lower():
        if ch in "aeiou":
            count += 1
    return count
```

One mark each for the loop, the test, handling capital letters, and returning the count. Accept a one-line solution with `sum`.

## Question 5 (3 marks)

```
def greet(name, greeting="Hello"):
    return f"{greeting}, {name}!"

greet("Mei")                   # "Hello, Mei!"
greet("Mei", "Good morning")   # "Good morning, Mei!"
```

One mark for the default, one for returning instead of printing, one for the two calls.

## Common problems to look for

- Students who print inside `count_vowels` instead of returning the count. Take off 1 mark.
- Students who test for capitals and small letters separately. This is correct, so do not take off marks, but show them `lower()`.
