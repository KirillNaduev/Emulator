; Вариант 8. Свёртка двух массивов по шесть беззнаковых слов.
; RESULT_LO/MID/HI идут от младшего слова к старшему, STATUS = 0 при успехе.
        PUSH A
        LOAD
        PUSH 6
        CMP
        JNZ invalid
        PUSH B
        LOAD
        PUSH 6
        CMP
        JNZ invalid
        PUSH A
        LOAD
        SETCNT
loop:
        PUSH POINTER_A
        LOAD
        LOAD
        PUSH POINTER_B
        LOAD
        LOAD
        MUL
        PUSH PROD_HI
        STORE
        PUSH PROD_LO
        STORE

        PUSH RESULT_LO
        LOAD
        PUSH PROD_LO
        LOAD
        ADD
        PUSH RESULT_LO
        STORE

        PUSH RESULT_MID
        LOAD
        PUSH PROD_HI
        LOAD
        ADC
        PUSH RESULT_MID
        STORE

        PUSH RESULT_HI
        LOAD
        PUSH 0
        ADC
        PUSH RESULT_HI
        STORE

        PUSH POINTER_A
        LOAD
        PUSH 1
        ADD
        PUSH POINTER_A
        STORE
        PUSH POINTER_B
        LOAD
        PUSH 1
        ADD
        PUSH POINTER_B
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
A:          .word 6, 1, 4, 5, 3, 1, 2
.org 0x110
B:          .word 6, 4, 7, 1, 2, 4, 3
.org 0x120
POINTER_A:  .word A+1
POINTER_B:  .word B+1
PROD_LO:    .word 0
PROD_HI:    .word 0
RESULT_LO:  .word 0
RESULT_MID: .word 0
RESULT_HI:  .word 0
STATUS:     .word 0
