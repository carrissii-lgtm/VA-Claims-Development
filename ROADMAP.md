# Roadmap

Built so far: see the module table in README.md. Remaining items from the end-to-end claim review, most beneficial
first. Each must cite the Title 38 paragraph it applies, with a test that the citation resolves.

1. ~~**Deadlines and effective dates.**~~ Done: `vaclaims/deadlines.py`. Intent to File holds the effective date for one year (§ 3.155(b)); a claim
   filed within a year of discharge dates to the day after separation (§ 3.400(b)(2)); one-year review windows,
   90-day Board evidence window, and the court deadline (statute). Optional export to Google Calendar.
2. **Condition discovery from service history.** From where and when the veteran served, list the presumptive
   conditions that apply: herbicide locations (§ 3.307(a)(6)), Camp Lejeune (§ 3.307(a)(7)), burn-pit locations
   (§ 3.320(a)(5)), Southwest Asia (§ 3.317(e)), radiation (§ 3.309(d)).
3. **Evidence inventory and records requests.** Per claim element, what is in hand and what is missing, and which
   records VA must help obtain (§ 3.159(c)).
4. **Separate ratings without pyramiding.** Flag symptoms that can be rated separately (§ 4.14) and the amputation
   rule (§ 4.68).
5. **Rating protection.** Proposed reductions (§ 3.105(e)), and the 10-year (§ 3.957) and 20-year (§ 3.951)
   protections.
6. **Decision-letter reader, AI mode.** An optional Claude-based reader (like `nexus draft --ai`) for letters the
   pattern matcher misses.
7. **Back pay in dollars.** Needs VA's yearly compensation-rate tables, which are not in Title 38.
