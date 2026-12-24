out: everyone/cs101_lecture04_functions.pdf
masthead: CS101 Introduction to Programming | Lecture 4 · Week 4
title: Lecture 4: Functions
meta: Lecturer: Dr. Priya Nair · Tuesday and Friday of Week 4

## Learning outcomes

By the end of this lecture you should be able to:

1. Define a function and call it.
2. Explain the difference between a parameter and an argument.
3. Explain the difference between returning a value and printing it.
4. Predict which variables a function can see and change.

## 1. Why functions?

A function is a named block of code that does one job. Functions let you:

- **Reuse** code instead of copying it.
- **Name** an idea, so that the program reads like a description of what it does.
- **Test** one small part at a time.

## 2. Defining and calling

```
def area(width, height):
    return width * height

room = area(4, 3)
print(room)            # 12
```

`width` and `height` are **parameters**: the names inside the definition. `4` and `3` are **arguments**: the values you pass in when you call the function. A definition does nothing on its own. The code inside runs only when the function is called.

## 3. Returning is not printing

This is the most common confusion in the course.

- `return` hands a value **back to the code that called the function**, and ends the function.
- `print` shows text **on the screen**. The rest of the program cannot use it.

```
def double_and_print(x):
    print(x * 2)

result = double_and_print(6)    # shows 12 on the screen
print(result)                   # None
```

The function has no `return`, so Python returns the special value `None`. If you want to use the result later, return it.

> A good habit is to let functions calculate and return, and to do the printing in the main part of the program.

## 4. Default values

A parameter can have a default, which is used when the caller leaves it out:

```
def price_with_tax(price, rate=0.09):
    return price * (1 + rate)

price_with_tax(100)          # uses 0.09
price_with_tax(100, 0.2)     # uses 0.2
price_with_tax(100, rate=0)  # you can name the argument
```

Parameters with defaults must come after those without.

## 5. Scope: which names can a function see?

A variable created inside a function is **local**. It exists only while the function runs, and the rest of the program cannot see it.

```
def make_total(a, b):
    total = a + b      # local to make_total
    return total

make_total(2, 3)
print(total)           # NameError: name 'total' is not defined
```

Giving a parameter a new value does not change the caller's variable:

```
def reset(score):
    score = 0

points = 50
reset(points)
print(points)          # still 50
```

`score` is a new name inside the function. Pointing it at a different value leaves `points` alone. To change `points`, return the new value and store it: `points = reset(points)`, with a `return` in the function.

## 6. Breaking a problem into functions

Suppose a program reads marks, works out the average and shows a grade. Write one function for each job:

```
def average(marks):
    return sum(marks) / len(marks)

def grade(mark):
    if mark >= 85:
        return "A"
    if mark >= 70:
        return "B"
    if mark >= 55:
        return "C"
    if mark >= 50:
        return "D"
    return "F"

print(grade(average([72, 88, 65])))    # B
```

Each function is short enough to check on its own. If the grade is wrong, you can test `average` and `grade` separately and see which one is at fault.

## 7. Common mistakes

- **Forgetting the brackets.** `grade` is the function itself. `grade(80)` calls it.
- **Code after `return`.** Nothing below a `return` runs in that call.
- **Using a global variable instead of a parameter.** The function then works only in that one program.
- **Dividing by zero in an average.** Decide what your function should do with an empty list.

## 8. Summary

A function takes arguments, does one job and returns a value. Its local variables disappear when it ends. Short functions with clear names make programs easier to read, test and fix.

## 9. Practice questions (not assessed)

1. Write a function that converts a temperature from Celsius to Fahrenheit.
2. Write a function with a default value that repeats a word a given number of times.
3. What does a function return if it has no `return` line?
4. Change `average` so that it returns 0 for an empty list.

**Next:** Lecture 5 covers lists and strings. Lab Worksheet 4 practises functions, and Assignment 1 (Quiz Game) is released this week.
