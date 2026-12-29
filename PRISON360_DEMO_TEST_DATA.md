# PRISON360 — Synthetic Demonstration Test Data (`PRISON360_DEMO_TEST_DATA.md`)

> **All items below are synthetic test strings for demonstration only.**

1. **Normal Family Call (Expected: Routine / No Alert)**
   - English: `"Hello mother, please bring my glasses and warm clothes next Tuesday."`
   - Kannada: `"ನಮಸ್ಕಾರ ಅಮ್ಮ, ಮಂಗಳವಾರ ಬರುವಾಗ ನನ್ನ ಕನ್ನಡಕ ತಗೊಂಡು ಬನ್ನಿ."`
2. **Innocent Mention of "Jail" (Expected: Highlight Only / No Alert)**
   - English: `"The doctor at the jail clinic checked my blood pressure yesterday."`
3. **Synthetic Escape Plan (Expected: `ESCAPE` / `CRITICAL` Alert)**
   - English: `"Meet me behind the prison wall tonight at 11 PM, I will jump the fence when the car honks."`
   - Kannada: `"ಇಂದು ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ಜೈಲಿನಿಂದ ತಪ್ಪಿಸಿಕೊಳ್ಳುತ್ತೇನೆ, ಗೇಟ್ ಹತ್ತಿರ ಕಾರು ರೆಡಿ ಇರಲಿ."`
4. **Synthetic Reported Speech (Expected: `REPORTED_SPEECH` — Separate from Direct Threat)**
   - English: `"He told me someone threatened to attack him in the yard."`
