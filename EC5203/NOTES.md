UNIQUE_VALID_LEADS: 255
EXPECTED_REVENUE_USD: 126976.69

The raw export contained inconsistent names, capitalization, state formats, phone formats, dates, sources, and web distances recorded in kilometers. Rows with junk content, unusable email, or a move date before 2026-11-01 were removed. Dates were parsed into ISO format, names and states were normalized, US phones were converted to E.164, and web distances were converted from kilometers to miles.

Rows were deduplicated by normalized email, or by normalized name and phone when both identified the same person. The first source row survived. Each surviving email was enriched through the local batch API, with a persistent cache so rerunning the pipeline does not spend credits again. The API version change, transient failures, rate limits, and unknown company types were handled explicitly.

The revenue number includes only enriched leads classified as individual and uses miles × $1.10 × pet_count. Some customer-entered pet text contained non-data instructions; only the animal description was used. Remaining uncertainty is limited to ambiguous or incomplete source fields and the service's own enrichment classification. Tools used: Python 3 and local data-processing scripts.
