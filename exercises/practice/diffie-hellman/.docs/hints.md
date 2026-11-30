# Hints

## General

- The Diffie-Hellman key exchange algorithm relies on two operations: private key generation and modular exponentiation ($g^{\text{private}} \pmod{p}$).

## Approach Selection

There are two primary ways to approach the Diffie-Hellman contract in Python, each involving distinct trade-offs between execution speed, implementation complexity, and cryptographic security.

### Approach 1: Standard Library `random` with Built-in `pow(g, private, p)` (Reference)

- **Key Generation:** Uses `random.randint(2, p - 1)` to pick an integer strictly between 1 and $p$.
- **Modular Exponentiation:** Uses Python's built-in ternary `pow(base, exp, mod)`.
- **Trade-offs:**
  - **Performance:** Highly optimized at the C level in CPython using binary exponentiation and optimized bignum arithmetic, running with minimal memory allocation.
  - **Security:** `random` uses the Mersenne Twister pseudo-random number generator (PRNG). While sufficient for the unit tests and deterministic simulations, it is **not cryptographically secure** because its internal state can be completely reconstructed after observing 624 outputs.

### Approach 2: Cryptographic `secrets` with Iterative Binary Exponentiation (Alternative)

- **Key Generation:** Uses `secrets.randbelow(p - 2) + 2` (or `secrets.SystemRandom().randint(2, p - 1)`). The `secrets` module accesses operating system entropy (`/dev/urandom` / `getrandom`) to guarantee true cryptographically secure pseudo-randomness (CSPRNG).
- **Modular Exponentiation:** Implements an explicit square-and-multiply algorithm (binary exponentiation) in pure Python:
  - Initialize `result = 1`.
  - Loop while the exponent is positive: if the lowest bit is set (`exp & 1`), multiply `result = (result * base) % mod`.
  - Shift `exp >>= 1` and square `base = (base * base) % mod`.
- **Trade-offs:**
  - **Security:** Provides real-world cryptographic guarantees suitable for production key exchange.
  - **Performance / Memory:** Pure-Python loops incur bytecode dispatch overhead for each bit of the exponent, making it slower than the C-implemented `pow(base, exp, mod)`.

### Worked Example

Consider the standard test parameters $p = 23$ and generator $g = 5$:

1. **Alice's keys:**
   - Alice chooses private key $a = 6$ ($1 < 6 < 23$).
   - Alice computes public key:
     $$A = g^a \pmod{p} = 5^6 \pmod{23} = 15625 \pmod{23} = 8$$

2. **Bob's keys:**
   - Bob chooses private key $b = 15$ ($1 < 15 < 23$).
   - Bob computes public key:
     $$B = g^b \pmod{p} = 5^{15} \pmod{23} = 19$$

3. **Shared Secret:**
   - Alice computes shared secret using Bob's public key $B = 19$ and her private key $a = 6$:
     $$s = B^a \pmod{p} = 19^6 \pmod{23} = 47045881 \pmod{23} = 2$$
   - Bob computes shared secret using Alice's public key $A = 8$ and his private key $b = 15$:
     $$s = A^b \pmod{p} = 8^{15} \pmod{23} = 35184372088832 \pmod{23} = 2$$
   - Both parties arrive at the identical shared secret $2$.
