# Leap canonical test cases

The first three canonical cases exercise the leap-year rule's divisibility checks in sequence: 2015 is rejected because it is not divisible by 4, 1970 is rejected even though it is divisible by 2 because it is not divisible by 4, and 1996 is accepted because it is divisible by 4 but not by 100. These examples distinguish the required remainder checks from weaker rules.

| UUID | Test | Rationale |
| --- | --- | --- |
| 6466b30d-519c-438e-935d-388224ab5223 | Year not divisible by 4 in a common year (2015) | A year not divisible by 4 is common. |
| ac227e82-ee82-4a09-9eb6-4f84331ffdb0 | Year divisible by 2, not by 4 in a common year (1970) | Being even is not enough; the year must be divisible by 4. |
| 4fe9b84c-8e65-489e-970b-856d60b8b78e | Year divisible by 4, not by 100 in a leap year (1996) | A year divisible by 4 is a leap year unless the century exception applies. |
| 7fc6aed7-e63c-48f5-ae05-5fe182f60a5d | Year divisible by 4 and 5 is still a leap year (1960) | Divisibility by 5 has no bearing on the rule; divisibility by 4 makes this a leap year. |
| 78a7848f-9667-4192-ae53-87b30c9a02dd | Year divisible by 100, not by 400 in a common year (2100) | Century years are common unless divisible by 400. |
| 9d70f938-537c-40a6-ba19-f50739ce8bac | Year divisible by 100 but not by 3 is still not a leap year (1900) | Divisibility by 3 does not change the century exception; 1900 is not divisible by 400. |
| 42ee56ad-d3e6-48f1-8e3f-c84078d916fc | Year divisible by 400 in a leap year (2000) | A century year divisible by 400 is a leap year. |
| 57902c77-6fe9-40de-8302-587b5c27121e | Year divisible by 400 but not by 125 is still a leap year (2400) | Divisibility by 125 is irrelevant; divisibility by 400 makes this a leap year. |
| c30331f6-f9f6-4881-ad38-8ca8c12520c1 | Year divisible by 200, not by 400 in a common year (1800) | Divisibility by 200 does not satisfy the century exception; the year must be divisible by 400. |

The test inputs, canonical-case selection baseline, expected and actual test results, and Python/pytest versions for local verification are recorded under work/R36-T051 by check.py.
