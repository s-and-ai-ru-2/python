def is_armstrong_number(number):
    digits = str(number)
    digit_count = len(digits)

    # Every digit is raised to the number's original digit count.
    return sum(int(digit) ** digit_count for digit in digits) == number
