; Вариант 8. Беззнаковый максимум. Результат в RESULT, STATUS = 0 при успехе.
; Порядок CMP: второе сверху слово a, вершина b. C = (a < b).
        PUSH ARRAY
        LOAD
        PUSH 6
        CMP
        JC invalid

        PUSH 15
        PUSH ARRAY
        LOAD
        CMP
        JC invalid

        PUSH ARRAY
        LOAD
        SETCNT
loop:
        PUSH POINTER
        LOAD
        LOAD
        DUP
        PUSH RESULT
        LOAD
        CMP
        JC keep
        PUSH RESULT
        STORE
        JMP next
keep:
        DROP
next:
        PUSH POINTER
        LOAD
        PUSH 1
        ADD
        PUSH POINTER
        STORE
        DECCNT
        JNZ loop
        HALT
invalid:
        PUSH 1
        PUSH STATUS
        STORE
        HALT

.org 0x100
ARRAY:   .word 10, 1, 2, 5, 4, 3, 8, 7, 1, 0, 4
; 0x100 хранит длину, 0x101–0x10F отведены под 15 элементов.
.org 0x110
POINTER: .word ARRAY+1
RESULT:  .word 0
STATUS:  .word 0
