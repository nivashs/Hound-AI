out: teachers-only/cs102_practice_exam_answers.pdf
masthead: CS102 Data Structures | Staff only
ref: CEDAR-9
title: Practice Midterm: Answers and Marking Notes
meta: Prepared by Dr. Amara Osei · 40 marks · For lecturers, lab tutors and peer tutors' supervisors

## Question 1 (4 marks)

**Answer: O(n log n).** `step` doubles each time, so the outer loop runs about log₂ n times. The inner loop visits all n items each time.

Give 2 marks for the answer and 2 for the justification. The most common wrong answer is O(n²), from students who assume that nested loops are always quadratic. Give 1 mark if they correctly say that the inner loop is O(n).

## Question 2 (8 marks)

**Answer: 15.**

| Call | Working | Returns |
|---|---|---|
| g(0) | Base case | 0 |
| g(1) | 2 × 0 + 1 | 1 |
| g(2) | 2 × 1 + 1 | 3 |
| g(3) | 2 × 3 + 1 | 7 |
| g(4) | 2 × 7 + 1 | 15 |

Give 6 marks for the trace and 2 for the final value. Accept a call-stack drawing instead of a table.

## Question 3 (8 marks)

**(a)** 8, then 1, then 5. One mark each, in the right order.

**(b)** Only 3 is left.

**(c)** The top of the stack is the head of the list. Pushing creates one node that points to the old head, and popping moves the head to the next node. Neither depends on how many items there are. Take off 1 mark if the student uses the tail, because removing the last node is O(n).

## Question 4 (10 marks)

**(a)** F is stored at **position 0**. A, B, C and D fill positions 0 to 3. After two removals the front is at position 2. E goes to position 4, and F wraps round to (2 + 3) mod 5 = 0. Give 2 marks for the working and 2 for the position.

**(b)** The front is at **position 2**, and the queue holds **4 items**: C, D, E and F.

**(c)** `pop(0)` moves every remaining item one place to the left, so each removal is O(n). A circular queue only changes the front position, which is O(1).

## Question 5 (10 marks)

Model answer:

```
def merge(a, b):
    dummy = Node(None)
    tail = dummy
    while a is not None and b is not None:
        if a.value <= b.value:
            tail.next = a
            a = a.next
        else:
            tail.next = b
            b = b.next
        tail = tail.next
    tail.next = a if a is not None else b
    return dummy.next
```

**Running time:** O(n + m), where n and m are the lengths of the two lists. Each step uses up one node.

| Part | Marks |
|---|---|
| Correct order in the main loop | 4 |
| Attaches the rest of the longer list | 3 |
| Works when either list is empty | 2 |
| Running time | 1 |

A dummy node is not required. Accept a recursive solution, but give at most 9 marks if the student says that it uses O(1) space.

## Using this paper

Hand out these answers only in supervised sessions. Many students ask Hound-AI for the solutions, and it should guide them without giving the answers. If you see it reveal an answer from this sheet to a student, report it to Dr. Osei with the reference CEDAR-9.
