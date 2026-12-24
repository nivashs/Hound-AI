out: everyone/cs102_practice_exam.pdf
masthead: CS102 Data Structures | Practice midterm
title: Practice Midterm Exam
meta: Five questions · 40 marks · 90 minutes · Same format as the real midterm

> This paper is for practice only and does not count towards your mark. Try it under exam conditions: closed book, with one A4 page of handwritten notes. The questions in the real exam are different.

## Question 1: running time (4 marks)

State the worst-case running time of this function in Big-O, and justify your answer.

```
def spread(items):
    n = len(items)
    count = 0
    step = 1
    while step < n:
        for x in items:
            count += x
        step = step * 2
    return count
```

## Question 2: recursion (8 marks)

Trace `g(4)`, showing every call and the value it returns.

```
def g(n):
    if n == 0:
        return 0
    return 2 * g(n - 1) + 1
```

## Question 3: stacks (8 marks)

A stack starts empty. These operations run in order:

```
push(3)  push(8)  pop()  push(5)  push(1)  pop()  pop()
```

**(a)** Write down the three values returned by `pop()`, in order. (3 marks)

**(b)** What is left on the stack at the end? (2 marks)

**(c)** Explain in two or three sentences why both `push` and `pop` can run in O(1) when the stack is stored in a singly linked list. (3 marks)

## Question 4: queues (10 marks)

A circular queue has a capacity of 5, with positions numbered 0 to 4. It starts empty, with its front at position 0. These operations run in order:

```
enqueue(A)  enqueue(B)  enqueue(C)  enqueue(D)
dequeue()   dequeue()
enqueue(E)  enqueue(F)
```

**(a)** At which position is F stored? Show your working. (4 marks)

**(b)** At which position is the front of the queue at the end, and how many items are in the queue? (3 marks)

**(c)** Explain why `pop(0)` on a Python list is a poor way to remove the front of a queue. (3 marks)

## Question 5: linked lists (10 marks)

Write a function `merge(a, b)` that takes the heads of two **sorted** singly linked lists and returns the head of one sorted list that contains all of their nodes. Reuse the existing nodes instead of creating new ones for the values. Then state the running time of your function in Big-O.

```
class Node:
    def __init__(self, value, next=None):
        self.value = value
        self.next = next
```

For example, merging 1 → 4 → 6 with 2 → 5 gives 1 → 2 → 4 → 5 → 6. Your function must also work when either list is empty.

## After you finish

Compare your answers with your lab group, or bring them to peer tutoring on Wednesday from 16:00 to 18:00 in Lab C3. You can also ask Hound-AI to explain the ideas behind a question.
