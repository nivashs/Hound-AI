out: everyone/cs101_lab_worksheet4.pdf
masthead: CS101 Introduction to Programming | Lab Worksheet 4
title: CS101 Lab Worksheet 4: Functions
meta: Released Monday of Week 4 · Due at the start of your Week 5 lab · 15 marks

Submit one Python file named `cs101_lab4.py`. Write your answers to the written questions as comments at the top of the file.

## Question 1 (2 marks)

Explain the difference between a parameter and an argument. Give a short example that shows both.

## Question 2 (3 marks)

What does this program print? Explain each line of the output.

```
def shift(x):
    x = x + 5
    return x

x = 20
shift(x)
print(x)
x = shift(x)
print(x)
```

## Question 3 (3 marks)

A student wrote this function to add tax to a price. The program stops with a `TypeError` on the last line. Explain why, and correct the function.

```
def add_tax(price):
    print(price * 1.09)

total = add_tax(50) + add_tax(30)
```

## Question 4 (4 marks)

Write a function `count_vowels(text)` that returns the number of vowels (a, e, i, o, u) in a piece of text. Capital letters count too. For example, `count_vowels("Apple Pie")` returns 4.

## Question 5 (3 marks)

Write a function `greet(name, greeting="Hello")` that returns a message such as "Hello, Mei!". Show two calls: one that uses the default greeting, and one that does not.

> **Getting help:** you may ask Hound-AI or a lab tutor to explain ideas and error messages. The code and answers you submit must be your own (Student Handbook, section 8).
