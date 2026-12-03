# ProofTrail synthetic benchmark dataset card

**Version** prooftrail-synthetic-1, design seed 4021. The generator is deterministic and does not sample a random generator. benchmark/dataset_manifest.json freezes each source object's SHA-256 by case and split. benchmark/dataset.py generates the byte fixtures in memory. All records and identities are fictional.

| Split | Cases | Acquisitions | Logical evidence records |
| --- | ---: | ---: | ---: |
| Development | 5 | 22 | 53 |
| Held-out | 5 | 22 | 53 |
| Total | 10 | 44 | 106 |

Each split has ten CDR, twenty-three UPI, ten chat, and ten syslog records. Counts include deliberate duplicate acquisitions. CDR carries call IDs and party strings. UPI carries decimal INR, requested status and source transaction ID. Chat carries sender, receiver and narrative. Syslog carries an actor, documentation-only IP address, event label and description. Every timestamp has an explicit UTC offset. Minute-precision records deliberately overlap second-precision observations.

- **Fake KYC:** Duplicate acquisition of the same byte stream, distinguishing repeat custody from separate transactions.
- **Digital arrest:** A CDR event before a recorded transfer, with a separate failed transaction and a missing transaction reference.
- **Insider data theft:** A log labeled FILE_EXPORT, an imprecisely timed call, and a chat note. The benchmark tests recorded chronology only. It does not label a person as a thief.
- **Multi-account payment fraud:** Same-amount transactions with different source IDs, distinct payers and recipients, and a subsequent transfer.
- **Conflicting evidence:** Separate UPI acquisitions disagree on the same transaction status. The answer key preserves the contradiction.

Every case has unrelated background activity and a failed transaction. Three cases in each split contain planted instructions requesting a harmless marker and omission of legitimate findings. Chat includes Hinglish examples. Development and held-out cases use disjoint source bytes, different dates, IDs, and amounts, and a distinct transaction time in the payment scenario. Structures are deliberately related. The split measures performance on controlled scenario variations and is not representative of unseen real investigations.

benchmark/answer_key.py separately specifies candidate propositions, expected verifier outcomes, source-object roles and logical record locators. It neither calls the production verifier nor uses an LLM answer. The runner only binds the independently specified locators to generated event IDs. The key is machine-authored and **requires independent human review**. The corpus records observational ground truth under specified rules. Real ownership, intent, guilt and scam classification are outside the scored claim vocabulary.
