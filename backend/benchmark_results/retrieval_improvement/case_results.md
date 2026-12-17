# Frozen retrieval case results

Wikipedia excerpts retain their source attribution and are reused under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), per [Wikipedia's reuse terms](https://en.wikipedia.org/wiki/Wikipedia:Copyrights). Only whitespace is flattened for display; factual text is not rewritten. Candidate traces also retain source revision IDs and exact extract offsets.

Reference labels are assistant-authored source-grounded expectations, not independent human judgments. The saved model outcomes did not define labels. Review fields remain blank. All scores are uncalibrated and all results experimental.

## d01 / baseline / development

Claim: The Eiffel Tower opened in 1889.

Reference: **SUPPORTED** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Eiffel Tower opened"]. Candidates: 2. Embedding status: healthy. Total: 2030.21 ms.

Search results: [{"query": "Eiffel Tower opened", "titles": ["Eiffel Tower (Six Flags)", "Gustave Eiffel", "Eiffel Tower replicas and derivatives"]}]

Source: [Gustave Eiffel](https://en.wikipedia.org/wiki/Gustave_Eiffel); embedding relevance=0.7400; E=0.934963; C=0.005166; N=0.059871.

> He is best known for the Eiffel Tower, designed by his company and built for the 1889 Universal Exposition in Paris, and his contribution to building the Statue of Liberty (Liberty Enlightening the World) in New York.

Source: [Gustave Eiffel](https://en.wikipedia.org/wiki/Gustave_Eiffel); embedding relevance=0.5594; E=0.000342; C=0.003035; N=0.996623.

> After his retirement from engineering, Eiffel focused on research into meteorology and aerodynamics, making significant contributions in both fields.

Reviewer notes: 

## d01 / candidate_v1 / development

Claim: The Eiffel Tower opened in 1889.

Reference: **SUPPORTED** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Eiffel Tower opened", "\"Eiffel Tower\""]. Candidates: 24. Embedding status: healthy. Total: 3083.91 ms.

Search results: [{"query": "Eiffel Tower opened", "titles": ["Eiffel Tower (Six Flags)", "Gustave Eiffel", "Eiffel Tower replicas and derivatives"]}, {"query": "\"Eiffel Tower\"", "titles": ["Eiffel Tower", "Champ de Mars", "List of names on the Eiffel Tower"]}]

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.7343; E=0.044047; C=0.924989; N=0.030964.

> The mayor of Blackpool, Sir John Bickerstaffe, was so impressed on seeing the Eiffel Tower at the 1889 exposition that he commissioned a similar tower to be built in his town. It opened in 1894 and is 158.1 m (519 ft) tall.

Source: [Eiffel Tower (Six Flags)](https://en.wikipedia.org/wiki/Eiffel_Tower_%28Six_Flags%29); embedding relevance=0.7132; E=0.000348; C=0.998360; N=0.001292.

> The Eiffel Tower at Kings Dominion was built by Bristol Steel. It is a twin with the similar structure at Kings Island, and was built to open with the park in 1975. It is the centerpiece of the park, located at the south end of International Street, beyond the fountains and main entrance of the park.

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.7024; E=0.018630; C=0.128034; N=0.853336.

> Originally there were laboratories for various experiments, and a small apartment reserved for Gustave Eiffel to entertain guests, which is now open to the public, complete with period decorations and lifelike mannequins of Eiffel and some of his notable guests.  From 1937 until 1981, there was a restaurant near the top of the tower. It was removed due to structural considerations; engineers had determined it was too heavy and was causing the tower to sag.

Reviewer notes: 

## d02 / baseline / development

Claim: Alexander Fleming discovered penicillin in 1928.

Reference: **SUPPORTED** — [fleming](https://www.nobelprize.org/prizes/medicine/1945/fleming/questions-and-answers/). Fleming discovered penicillin in 1928.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Alexander Fleming discovered penicillin"]. Candidates: 2. Embedding status: healthy. Total: 246.77 ms.

Search results: [{"query": "Alexander Fleming discovered penicillin", "titles": ["Discovery of penicillin", "Alexander Fleming", "Penicillin"]}]

Source: [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming); embedding relevance=0.7831; E=0.000589; C=0.008227; N=0.991183.

> Sir Alexander Fleming (6 August 1881 – 11 March 1955) was a Scottish physician and microbiologist.

Source: [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming); embedding relevance=0.6233; E=0.000326; C=0.619365; N=0.380309.

> == Early life and education == Born on 6 August 1881 at Lochfield farm near Darvel, in Ayrshire, Scotland, Alexander Fleming...

Reviewer notes: 

## d02 / candidate_v1 / development

Claim: Alexander Fleming discovered penicillin in 1928.

Reference: **SUPPORTED** — [fleming](https://www.nobelprize.org/prizes/medicine/1945/fleming/questions-and-answers/). Fleming discovered penicillin in 1928.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Alexander Fleming discovered penicillin", "\"Alexander Fleming\""]. Candidates: 24. Embedding status: healthy. Total: 2664.61 ms.

Search results: [{"query": "Alexander Fleming discovered penicillin", "titles": ["Discovery of penicillin", "Alexander Fleming", "Penicillin"]}, {"query": "\"Alexander Fleming\"", "titles": ["Alexander Fleming", "St Mary's Hospital, London", "Charles Alexander Fleming"]}]

Source: [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming); embedding relevance=0.8344; E=0.993459; C=0.000997; N=0.005544.

> Sir Alexander Fleming (6 August 1881 – 11 March 1955) was a Scottish physician and microbiologist. He shared the 1945 Nobel Prize in Physiology or Medicine with Howard Florey and Ernst Chain "for the discovery of penicillin and its curative effect in various infectious diseases". This was the first antibiotic substance discovered. His discovery in 1928 of what was later named benzylpenicillin (or penicillin G) from the mould Penicillium rubens has been described as the "single greatest victory ever achieved over disease".

Source: [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming); embedding relevance=0.8291; E=0.003010; C=0.944236; N=0.052754.

> Sir Alexander Fleming (6 August 1881 – 11 March 1955) was a Scottish physician and microbiologist. He shared the 1945 Nobel Prize in Physiology or Medicine with Howard Florey and Ernst Chain "for the discovery of penicillin and its curative effect in various infectious diseases". This was the first antibiotic substance discovered.

Source: [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming); embedding relevance=0.8244; E=0.001121; C=0.016524; N=0.982355.

> Fleming's discovery of penicillin changed the world of modern medicine by introducing the age of useful antibiotics; penicillin has saved, and is still saving, millions of people around the world. The laboratory at St Mary's Hospital where Fleming discovered penicillin is home to the Fleming Museum, a popular London attraction. His alma mater, St Mary's Hospital Medical School, merged with Imperial College London in 1988.

Reviewer notes: 

## d03 / baseline / development

Claim: No human has walked on Mars.

Reference: **SUPPORTED** — [mars](https://naturalhistory.si.edu/sites/default/files/media/file/210308ssh-companion-fact-sheet-mars.pdf). No humans have visited Mars; future mission timing is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["No human walked Mars"]. Candidates: 2. Embedding status: healthy. Total: 344.20 ms.

Search results: [{"query": "No human walked Mars", "titles": ["Human mission to Mars", "Colonization of Mars", "List of crewed Mars mission plans"]}]

Source: [Colonization of Mars](https://en.wikipedia.org/wiki/Colonization_of_Mars); embedding relevance=0.5768; E=0.000354; C=0.993358; N=0.006288.

> The colonization of Mars is the proposed process of establishing permanent human settlements on the planet Mars.

Source: [Colonization of Mars](https://en.wikipedia.org/wiki/Colonization_of_Mars); embedding relevance=0.5457; E=0.000703; C=0.990795; N=0.008502.

> The settlement of Mars would require the migration of humans to the planet, the establishment of a permanent human presence, and the use of local resources.

Reviewer notes: 

## d03 / candidate_v1 / development

Claim: No human has walked on Mars.

Reference: **SUPPORTED** — [mars](https://naturalhistory.si.edu/sites/default/files/media/file/210308ssh-companion-fact-sheet-mars.pdf). No humans have visited Mars; future mission timing is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["No human walked Mars", "\"Mars\""]. Candidates: 24. Embedding status: healthy. Total: 2671.27 ms.

Search results: [{"query": "No human walked Mars", "titles": ["Human mission to Mars", "Colonization of Mars", "List of crewed Mars mission plans"]}, {"query": "\"Mars\"", "titles": ["Bruno Mars", "Mars", "Mars Inc."]}]

Source: [Mars](https://en.wikipedia.org/wiki/Mars); embedding relevance=0.6600; E=0.036271; C=0.788219; N=0.175510.

> Mars is an often proposed target for future crewed exploration missions, though no such mission is currently planned.

Source: [Mars](https://en.wikipedia.org/wiki/Mars); embedding relevance=0.6127; E=0.016177; C=0.129825; N=0.853998.

> The first spacecraft from Earth to visit Mars was Mars 1 of the Soviet Union, which flew by in 1963, but contact was lost en route.

Source: [Mars](https://en.wikipedia.org/wiki/Mars); embedding relevance=0.5956; E=0.004354; C=0.879438; N=0.116209.

> Until 1997 and after Viking 1 shut down in 1982, Mars was only visited by three unsuccessful probes, two flying past without contact (Phobos 1, 1988; Mars Observer, 1993), and one (Phobos 2 1989) malfunctioning in orbit before reaching its destination Phobos.

Reviewer notes: 

## d04 / baseline / development

Claim: World War II ended in 1945.

Reference: **SUPPORTED** — [wwii](https://visit.archives.gov/whats-on/explore-exhibits/80-years-end-world-war-ii). World War II ended in 1945.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["World War II ended"]. Candidates: 2. Embedding status: healthy. Total: 297.73 ms.

Search results: [{"query": "World War II ended", "titles": ["End of World War II in Europe", "End of World War II in Asia", "World War II"]}]

Source: [World War II](https://en.wikipedia.org/wiki/World_War_II); embedding relevance=0.7674; E=0.857915; C=0.020862; N=0.121223.

> World War II, or the Second World War (1 September 1939 – 2 September 1945), was a global conflict between two coalitions: the Allies and the Axis powers.

Source: [World War II](https://en.wikipedia.org/wiki/World_War_II); embedding relevance=0.6842; E=0.000234; C=0.003186; N=0.996580.

> World War II was the deadliest conflict in history, causing the deaths of 60 to 75 million people, a majority of whom were civilians.

Reviewer notes: 

## d04 / candidate_v1 / development

Claim: World War II ended in 1945.

Reference: **SUPPORTED** — [wwii](https://visit.archives.gov/whats-on/explore-exhibits/80-years-end-world-war-ii). World War II ended in 1945.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["World War II ended", "\"World War II\""]. Candidates: 24. Embedding status: healthy. Total: 3366.10 ms.

Search results: [{"query": "World War II ended", "titles": ["End of World War II in Europe", "End of World War II in Asia", "World War II"]}, {"query": "\"World War II\"", "titles": ["World War II", "Allies of World War II", "North African campaign"]}]

Source: [End of World War II in Europe](https://en.wikipedia.org/wiki/End_of_World_War_II_in_Europe); embedding relevance=0.9392; E=0.990242; C=0.000736; N=0.009022.

> World War II ended in Europe in May 1945.

Source: [End of World War II in Europe](https://en.wikipedia.org/wiki/End_of_World_War_II_in_Europe); embedding relevance=0.8499; E=0.991763; C=0.000614; N=0.007624.

> Aftermath of World War II – Events after the end of the war in 1945

Source: [End of World War II in Europe](https://en.wikipedia.org/wiki/End_of_World_War_II_in_Europe); embedding relevance=0.8097; E=0.019710; C=0.001033; N=0.979257.

> Surrender of Japan – End of World War II

Reviewer notes: 

## d05 / baseline / development

Claim: Jane Austen wrote Pride and Prejudice.

Reference: **SUPPORTED** — [austen](https://www.folger.edu/explore/the-stuart-and-mimi-rose-collection/jane-austen/). Jane Austen wrote Pride and Prejudice.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Jane Austen wrote Pride Prejudice"]. Candidates: 2. Embedding status: healthy. Total: 231.38 ms.

Search results: [{"query": "Jane Austen wrote Pride Prejudice", "titles": ["Pride and Prejudice and Zombies", "Pride and Prejudice", "Pride and Prejudice and Zombies (film)"]}]

Source: [Pride and Prejudice](https://en.wikipedia.org/wiki/Pride_and_Prejudice); embedding relevance=0.9094; E=0.995509; C=0.000355; N=0.004135.

> Pride and Prejudice is a novel by English author Jane Austen.

Source: [Pride and Prejudice](https://en.wikipedia.org/wiki/Pride_and_Prejudice); embedding relevance=0.7012; E=0.015765; C=0.000327; N=0.983908.

> Pride and Prejudice has consistently appeared near the top of lists of "most-loved books" among literary scholars and the reading public.

Reviewer notes: 

## d05 / candidate_v1 / development

Claim: Jane Austen wrote Pride and Prejudice.

Reference: **SUPPORTED** — [austen](https://www.folger.edu/explore/the-stuart-and-mimi-rose-collection/jane-austen/). Jane Austen wrote Pride and Prejudice.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Jane Austen wrote Pride Prejudice", "\"Jane Austen\""]. Candidates: 24. Embedding status: healthy. Total: 1738.48 ms.

Search results: [{"query": "Jane Austen wrote Pride Prejudice", "titles": ["Pride and Prejudice and Zombies", "Pride and Prejudice", "Pride and Prejudice and Zombies (film)"]}, {"query": "\"Jane Austen\"", "titles": ["Jane Austen", "Sense and Sensibility", "Janeite"]}]

Source: [Jane Austen](https://en.wikipedia.org/wiki/Jane_Austen); embedding relevance=0.7711; E=0.969123; C=0.015740; N=0.015138.

> In 1796, Austen began a second novel, First Impressions (later published as Pride and Prejudice).

Source: [Jane Austen](https://en.wikipedia.org/wiki/Jane_Austen); embedding relevance=0.7658; E=0.944999; C=0.030144; N=0.024857.

> Her use of social commentary, realism, wit, and irony have earned her acclaim amongst critics and scholars. Austen wrote major novels before the age of 22, but she was not published until she was 35. The anonymously published Sense and Sensibility (1811), Pride and Prejudice (1813), Mansfield Park (1814), and Emma (1815) were moderate successes, but they did not bring her public fame in her lifetime. She wrote two other novels—Northanger Abbey and Persuasion, both published posthumously in 1817—and began another, eventually titled Sanditon, but it was left unfinished on her death.

Source: [Jane Austen](https://en.wikipedia.org/wiki/Jane_Austen); embedding relevance=0.7527; E=0.966857; C=0.010349; N=0.022794.

> Austen wrote major novels before the age of 22, but she was not published until she was 35. The anonymously published Sense and Sensibility (1811), Pride and Prejudice (1813), Mansfield Park (1814), and Emma (1815) were moderate successes, but they did not bring her public fame in her lifetime. She wrote two other novels—Northanger Abbey and Persuasion, both published posthumously in 1817—and began another, eventually titled Sanditon, but it was left unfinished on her death. She also left behind three volumes of juvenile writings in manuscript, the short epistolary novel Lady Susan, and the unfinished novel The Watsons.

Reviewer notes: 

## d06 / baseline / development

Claim: The Eiffel Tower opened in 1989.

Reference: **CONTRADICTED** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Eiffel Tower opened"]. Candidates: 2. Embedding status: healthy. Total: 245.61 ms.

Search results: [{"query": "Eiffel Tower opened", "titles": ["Eiffel Tower (Six Flags)", "Gustave Eiffel", "Eiffel Tower replicas and derivatives"]}]

Source: [Gustave Eiffel](https://en.wikipedia.org/wiki/Gustave_Eiffel); embedding relevance=0.6906; E=0.000228; C=0.997006; N=0.002766.

> He is best known for the Eiffel Tower, designed by his company and built for the 1889 Universal Exposition in Paris, and his contribution to building the Statue of Liberty (Liberty Enlightening the World) in New York.

Source: [Gustave Eiffel](https://en.wikipedia.org/wiki/Gustave_Eiffel); embedding relevance=0.5605; E=0.000353; C=0.007136; N=0.992511.

> After his retirement from engineering, Eiffel focused on research into meteorology and aerodynamics, making significant contributions in both fields.

Reviewer notes: 

## d06 / candidate_v1 / development

Claim: The Eiffel Tower opened in 1989.

Reference: **CONTRADICTED** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Eiffel Tower opened", "\"Eiffel Tower\""]. Candidates: 24. Embedding status: healthy. Total: 441.55 ms.

Search results: [{"query": "Eiffel Tower opened", "titles": ["Eiffel Tower (Six Flags)", "Gustave Eiffel", "Eiffel Tower replicas and derivatives"]}, {"query": "\"Eiffel Tower\"", "titles": ["Eiffel Tower", "Champ de Mars", "List of names on the Eiffel Tower"]}]

Source: [Eiffel Tower (Six Flags)](https://en.wikipedia.org/wiki/Eiffel_Tower_%28Six_Flags%29); embedding relevance=0.7196; E=0.000198; C=0.997088; N=0.002715.

> The two Eiffel Towers in Six Flags parks—one at Kings Dominion and one at Kings Island—are replicas of the Eiffel Tower in Paris, France. They each opened with their respective park, the first at Kings Island in 1972 and the second at Kings Dominion in 1975.

Source: [Eiffel Tower (Six Flags)](https://en.wikipedia.org/wiki/Eiffel_Tower_%28Six_Flags%29); embedding relevance=0.7055; E=0.000240; C=0.998108; N=0.001652.

> The Eiffel Tower at Kings Dominion was built by Bristol Steel. It is a twin with the similar structure at Kings Island, and was built to open with the park in 1975. It is the centerpiece of the park, located at the south end of International Street, beyond the fountains and main entrance of the park.

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.7045; E=0.000250; C=0.994057; N=0.005693.

> Originally there were laboratories for various experiments, and a small apartment reserved for Gustave Eiffel to entertain guests, which is now open to the public, complete with period decorations and lifelike mannequins of Eiffel and some of his notable guests.  From 1937 until 1981, there was a restaurant near the top of the tower. It was removed due to structural considerations; engineers had determined it was too heavy and was causing the tower to sag. This restaurant was sold to an American restaurateur and transported to New York and then New Orleans.

Reviewer notes: 

## d07 / baseline / development

Claim: Marie Curie discovered penicillin in 1928.

Reference: **CONTRADICTED** — [fleming](https://www.nobelprize.org/prizes/medicine/1945/fleming/questions-and-answers/). Fleming discovered penicillin in 1928.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: True.

Queries: ["Marie Curie discovered penicillin"]. Candidates: 2. Embedding status: healthy. Total: 1595.59 ms.

Search results: [{"query": "Marie Curie discovered penicillin", "titles": ["History of penicillin", "Women in chemistry", "Gwacheon National Science Museum"]}]

Source: [History of penicillin](https://en.wikipedia.org/wiki/History_of_penicillin); embedding relevance=0.7065; E=0.000897; C=0.995854; N=0.003249.

> While working at St Mary's Hospital in London in 1928, Scottish physician Alexander Fleming was the first to show experimentally that a Penicillium mould secretes an antibacterial substance, which he named "penicillin".

Source: [History of penicillin](https://en.wikipedia.org/wiki/History_of_penicillin); embedding relevance=0.6896; E=0.002852; C=0.044056; N=0.953092.

> The work on penicillin at St Mary's ended in 1929.

Reviewer notes: 

## d07 / candidate_v1 / development

Claim: Marie Curie discovered penicillin in 1928.

Reference: **CONTRADICTED** — [fleming](https://www.nobelprize.org/prizes/medicine/1945/fleming/questions-and-answers/). Fleming discovered penicillin in 1928.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Marie Curie discovered penicillin", "\"Marie Curie\""]. Candidates: 24. Embedding status: healthy. Total: 3312.81 ms.

Search results: [{"query": "Marie Curie discovered penicillin", "titles": ["History of penicillin", "Women in chemistry", "Gwacheon National Science Museum"]}, {"query": "\"Marie Curie\"", "titles": ["Marie Curie", "Pierre and Marie Curie University", "Marie Curie (charity)"]}]

Source: [Marie Curie](https://en.wikipedia.org/wiki/Marie_Curie); embedding relevance=0.7026; E=0.000480; C=0.683244; N=0.316276.

> Maria Salomea Skłodowska Curie  (née Skłodowska; 7 November 1867 – 4 July 1934), better known as Marie Curie, was a Polish and naturalised-French physicist and chemist. She shared the 1903 Nobel Prize in Physics with her husband, Pierre Curie, "for their joint researches on the  radioactivity phenomena discovered by Professor Henri Becquerel".

Source: [Marie Curie](https://en.wikipedia.org/wiki/Marie_Curie); embedding relevance=0.6826; E=0.000129; C=0.976667; N=0.023204.

> Maria Salomea Skłodowska Curie  (née Skłodowska; 7 November 1867 – 4 July 1934), better known as Marie Curie, was a Polish and naturalised-French physicist and chemist. She shared the 1903 Nobel Prize in Physics with her husband, Pierre Curie, "for their joint researches on the  radioactivity phenomena discovered by Professor Henri Becquerel". She won the 1911 Nobel Prize in Chemistry "[for] the discovery of the elements radium and polonium, by the isolation of radium and the study of the nature and compounds of this remarkable element".

Source: [Marie Curie](https://en.wikipedia.org/wiki/Marie_Curie); embedding relevance=0.6746; E=0.000673; C=0.083426; N=0.915901.

> During the First World War, she developed mobile radiography units to provide X-ray services to field hospitals. While a French citizen, Curie, who used both surnames, never lost her sense of Polish identity. She taught her daughters the Polish language and took them on visits to Poland. She named the first chemical element she and Pierre discovered polonium, after her native country.

Reviewer notes: 

## d08 / baseline / development

Claim: Humans may land on Mars in the 2030s.

Reference: **INSUFFICIENT_EVIDENCE** — [mars](https://naturalhistory.si.edu/sites/default/files/media/file/210308ssh-companion-fact-sheet-mars.pdf). No humans have visited Mars; future mission timing is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Humans may land Mars s"]. Candidates: 2. Embedding status: healthy. Total: 1312.94 ms.

Search results: [{"query": "Humans may land Mars s", "titles": ["Human mission to Mars", "List of missions to Mars", "Mars rover"]}]

Source: [Mars rover](https://en.wikipedia.org/wiki/Mars_rover); embedding relevance=0.7037; E=0.001947; C=0.010960; N=0.987093.

> A more recent development is the Mars helicopter.

Source: [Mars rover](https://en.wikipedia.org/wiki/Mars_rover); embedding relevance=0.6395; E=0.003235; C=0.007748; N=0.989017.

> As of May 2021, there have been six successful robotically operated Mars rovers; the first five, managed by the American NASA Jet Propulsion Laboratory, were (by date of Mars landing): Sojourner (1997), Spirit (2004–2010), Opportunity (2004–2018), Curiosity (2012–present), and Perseverance (2021–present).

Reviewer notes: 

## d08 / candidate_v1 / development

Claim: Humans may land on Mars in the 2030s.

Reference: **INSUFFICIENT_EVIDENCE** — [mars](https://naturalhistory.si.edu/sites/default/files/media/file/210308ssh-companion-fact-sheet-mars.pdf). No humans have visited Mars; future mission timing is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: True.

Queries: ["Humans may land Mars s", "\"Mars\""]. Candidates: 24. Embedding status: healthy. Total: 392.53 ms.

Search results: [{"query": "Humans may land Mars s", "titles": ["Human mission to Mars", "List of missions to Mars", "Mars rover"]}, {"query": "\"Mars\"", "titles": ["Bruno Mars", "Mars", "Mars Inc."]}]

Source: [Mars](https://en.wikipedia.org/wiki/Mars); embedding relevance=0.6311; E=0.000456; C=0.002115; N=0.997429.

> Mars is approximately half the diameter of Earth or twice that of the Moon, with a surface area only slightly less than the total area of Earth's dry land.

Source: [Mars](https://en.wikipedia.org/wiki/Mars); embedding relevance=0.5760; E=0.000433; C=0.007749; N=0.991819.

> Mars retains some water, in the ground as well as thinly in the atmosphere, forming cirrus clouds, fog, frost, larger polar regions of permafrost and ice caps (with seasonal CO2 snow), but no bodies of liquid surface water. Its surface gravity is roughly a third of Earth's or double that of the Moon. Its mean diameter, 6,779 km (4,212 mi), is about half the Earth's, or twice the Moon's, and its surface area is around the size of all the dry land of Earth.

Source: [Human mission to Mars](https://en.wikipedia.org/wiki/Human_mission_to_Mars); embedding relevance=0.7926; E=0.986471; C=0.000636; N=0.012892.

> The first crewed Mars Mission, which would include sending astronauts to Mars, orbiting Mars, and returning to Earth, is proposed for the 2030s.

Reviewer notes: 

## d09 / baseline / development

Claim: The Eiffel Tower contains a secret aquarium.

Reference: **INSUFFICIENT_EVIDENCE** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Eiffel Tower contains secret aquarium"]. Candidates: 2. Embedding status: healthy. Total: 1228.54 ms.

Search results: [{"query": "Eiffel Tower contains secret aquarium", "titles": ["Tokyo Tower", "CN Tower", "Tokyo Skytree"]}]

Source: [CN Tower](https://en.wikipedia.org/wiki/CN_Tower); embedding relevance=0.5068; E=0.000140; C=0.995295; N=0.004565.

> In 1995, the CN Tower was declared one of the modern Seven Wonders of the World by the American Society of Civil Engineers.

Source: [CN Tower](https://en.wikipedia.org/wiki/CN_Tower); embedding relevance=0.4339; E=0.000064; C=0.983955; N=0.015981.

> Following the railway's decision to divest non-core freight railway assets prior to the company's privatization in 1995, it transferred the tower to the Canada Lands Company, a federal Crown corporation responsible for the government's real estate portfolio.

Reviewer notes: 

## d09 / candidate_v1 / development

Claim: The Eiffel Tower contains a secret aquarium.

Reference: **INSUFFICIENT_EVIDENCE** — [eiffel](https://www.toureiffel.paris/en/news/history-and-culture/133-years-and-1083-feet). The tower opened to the public in 1889.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Eiffel Tower contains secret aquarium", "\"Eiffel Tower\""]. Candidates: 24. Embedding status: healthy. Total: 821.32 ms.

Search results: [{"query": "Eiffel Tower contains secret aquarium", "titles": ["Tokyo Tower", "CN Tower", "Tokyo Skytree"]}, {"query": "\"Eiffel Tower\"", "titles": ["Eiffel Tower", "Champ de Mars", "List of names on the Eiffel Tower"]}]

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.5841; E=0.000281; C=0.939385; N=0.060334.

> According to interviews, in 1967, Montreal Mayor Jean Drapeau negotiated a secret agreement with Charles de Gaulle for the tower to be dismantled and temporarily relocated to Montreal to serve as a landmark and tourist attraction during Expo 67.

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.5593; E=0.000908; C=0.685012; N=0.314079.

> According to interviews, in 1967, Montreal Mayor Jean Drapeau negotiated a secret agreement with Charles de Gaulle for the tower to be dismantled and temporarily relocated to Montreal to serve as a landmark and tourist attraction during Expo 67. The plan was allegedly vetoed by the company operating the tower out of fear that the French government could refuse permission for the tower to be restored in its original location. In 1982, the original lifts between the second and third levels were replaced after 97 years in service. These had been closed to the public between November and March because the water in the hydraulic drive tended to freeze.

Source: [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower); embedding relevance=0.5211; E=0.000501; C=0.033676; N=0.965824.

> Eiffel pointed out to a journalist that it was premature to judge the effect of the tower solely on the basis of the drawings, that the Champ de Mars was distant enough from the monuments mentioned in the protest for there to be little risk of the tower overwhelming them, and putting the aesthetic argument for the tower: "Do not the laws of natural forces always conform to the secret laws of harmony?"

Reviewer notes: 

## h01 / baseline / held_out

Claim: The Rosetta Stone was discovered in 1799.

Reference: **SUPPORTED** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: False.

Queries: ["Rosetta Stone discovered"]. Candidates: 2. Embedding status: healthy. Total: 3885.48 ms.

Search results: [{"query": "Rosetta Stone discovered", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Rosetta Stone decree"]}]

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7443; E=0.000163; C=0.985458; N=0.014378.

> The Rosetta Stone is a stele of granodiorite inscribed with three versions of a decree issued in 196 BC during the Ptolemaic dynasty of Egypt, on behalf of King Ptolemy V Epiphanes.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.5875; E=0.000219; C=0.004468; N=0.995313.

> The decree has only minor differences across the three versions, making the Rosetta Stone key to deciphering the Egyptian scripts.

Reviewer notes: 

## h01 / candidate_v1 / held_out

Claim: The Rosetta Stone was discovered in 1799.

Reference: **SUPPORTED** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Rosetta Stone discovered", "\"Rosetta Stone\""]. Candidates: 24. Embedding status: healthy. Total: 2390.84 ms.

Search results: [{"query": "Rosetta Stone discovered", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Rosetta Stone decree"]}, {"query": "\"Rosetta Stone\"", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Double Dragon 3: The Rosetta Stone"]}]

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7859; E=0.996700; C=0.000793; N=0.002507.

> The discovery of the Rosetta Stone in 1799 provided critical missing information, gradually revealed by a succession of scholars, that eventually allowed Jean-François Champollion to solve the puzzle that Kircher had called the riddle of the Sphinx.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7350; E=0.011546; C=0.641913; N=0.346542.

> The Rosetta Stone is listed as "a stone of black granodiorite, bearing three inscriptions ... found at Rosetta" in a contemporary catalogue of the artefacts discovered by the French expedition and surrendered to British troops in 1801. At some period after its arrival in London, the inscriptions were coloured in white chalk to make them more legible, and the remaining surface was covered with a layer of carnauba wax designed to protect it from visitors' fingers. This gave a dark colour to the stone that led to its mistaken identification as black basalt.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7335; E=0.013117; C=0.521654; N=0.465229.

> The Rosetta Stone is listed as "a stone of black granodiorite, bearing three inscriptions ... found at Rosetta" in a contemporary catalogue of the artefacts discovered by the French expedition and surrendered to British troops in 1801.

Reviewer notes: 

## h02 / baseline / held_out

Claim: Ada Lovelace was born in 1815.

Reference: **SUPPORTED** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Ada Lovelace born"]. Candidates: 2. Embedding status: healthy. Total: 1117.67 ms.

Search results: [{"query": "Ada Lovelace born", "titles": ["Ada Lovelace", "Linda Lovelace", "William King-Noel, 1st Earl of Lovelace"]}]

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.6972; E=0.893122; C=0.008106; N=0.098771.

> Augusta Ada King, Countess of Lovelace (née Byron; 10 December 1815 – 27 November 1852), also known as Ada Lovelace, was an English mathematician and writer chiefly known for work on Charles Babbage's proposed mechanical general-purpose computer, the analytical engine.

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.5377; E=0.006341; C=0.019160; N=0.974499.

> Lord Byron separated from his wife a month after Ada was born, and died when she was eight.

Reviewer notes: 

## h02 / candidate_v1 / held_out

Claim: Ada Lovelace was born in 1815.

Reference: **SUPPORTED** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Ada Lovelace born", "\"Ada Lovelace\""]. Candidates: 24. Embedding status: healthy. Total: 2228.35 ms.

Search results: [{"query": "Ada Lovelace born", "titles": ["Ada Lovelace", "Linda Lovelace", "William King-Noel, 1st Earl of Lovelace"]}, {"query": "\"Ada Lovelace\"", "titles": ["Ada Lovelace Day", "Ada Lovelace", "Ada Lovelace (microarchitecture)"]}]

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.7539; E=0.000772; C=0.013637; N=0.985590.

> The bicentenary of Ada Lovelace's birth was celebrated with a number of events, including:

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.6980; E=0.007914; C=0.376071; N=0.616015.

> Lord Byron separated from his wife a month after Ada was born, and died when she was eight. Although often ill in childhood, Lovelace pursued her studies assiduously. She married William King in 1835.

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.6084; E=0.000598; C=0.904023; N=0.095379.

> They spent their honeymoon at Ashley Combe near Porlock Weir, Somerset, which had been built as a hunting lodge in 1799 and was improved by King in preparation for their honeymoon. It later became their summer retreat and was further improved during this time. From 1845, the family's main house was Horsley Towers, built in the Tudorbethan fashion by the architect of the Houses of Parliament, Charles Barry, and later greatly enlarged to Lovelace's own designs. They had three children: Byron (born 1836); Anne Isabella (called Annabella, born 1837); and Ralph Gordon (born 1839).

Reviewer notes: 

## h03 / baseline / held_out

Claim: Ganymede is the largest moon in the Solar System.

Reference: **SUPPORTED** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Ganymede largest moon Solar System"]. Candidates: 2. Embedding status: healthy. Total: 1286.92 ms.

Search results: [{"query": "Ganymede largest moon Solar System", "titles": ["Ganymede (moon)", "Galilean moons", "Moons of Jupiter"]}]

Source: [Galilean moons](https://en.wikipedia.org/wiki/Galilean_moons); embedding relevance=0.9172; E=0.994112; C=0.000612; N=0.005276.

> The largest, Ganymede, is the largest moon in the Solar System and surpasses the planet Mercury in size (though not mass).

Source: [Galilean moons](https://en.wikipedia.org/wiki/Galilean_moons); embedding relevance=0.6943; E=0.007723; C=0.613275; N=0.379002.

> All four, along with Titan, Triton, and Earth's Moon, are larger than any of the Solar System's dwarf planets.

Reviewer notes: 

## h03 / candidate_v1 / held_out

Claim: Ganymede is the largest moon in the Solar System.

Reference: **SUPPORTED** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Ganymede largest moon Solar System", "\"Ganymede\""]. Candidates: 24. Embedding status: healthy. Total: 2288.88 ms.

Search results: [{"query": "Ganymede largest moon Solar System", "titles": ["Ganymede (moon)", "Galilean moons", "Moons of Jupiter"]}, {"query": "\"Ganymede\"", "titles": ["Ganymede (moon)", "Ganymede (mythology)", "Galilean moons"]}]

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.9215; E=0.989373; C=0.001023; N=0.009604.

> With a diameter of about 5,270 kilometres (3,270 mi) and a mass of 1.48×1020 tonnes (1.48×1023 kg; 3.26×1023 lb), Ganymede is the largest and most massive moon in the Solar System.

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.9108; E=0.980590; C=0.002240; N=0.017171.

> With a diameter of about 5,270 kilometres (3,270 mi) and a mass of 1.48×1020 tonnes (1.48×1023 kg; 3.26×1023 lb), Ganymede is the largest and most massive moon in the Solar System. It is slightly more massive than the second most massive moon, Saturn's satellite Titan, and is more than twice as massive as the Earth's Moon.

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.9081; E=0.991756; C=0.000436; N=0.007808.

> Ganymede is a natural satellite of Jupiter and is the largest and most massive moon in the Solar System.

Reviewer notes: 

## h04 / baseline / held_out

Claim: Canberra is the capital of Australia.

Reference: **SUPPORTED** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Canberra capital Australia"]. Candidates: 2. Embedding status: healthy. Total: 1224.33 ms.

Search results: [{"query": "Canberra capital Australia", "titles": ["Canberra", "Australian Capital Territory", "List of Australian capital cities"]}]

Source: [Australian Capital Territory](https://en.wikipedia.org/wiki/Australian_Capital_Territory); embedding relevance=0.8592; E=0.994707; C=0.000541; N=0.004752.

> Canberra, the capital city of Australia, is situated within the territory and is the territory's primate city.

Source: [Australian Capital Territory](https://en.wikipedia.org/wiki/Australian_Capital_Territory); embedding relevance=0.7132; E=0.409209; C=0.459848; N=0.130943.

> Following discussion and exploration of various sites within New South Wales, the Seat of Government Act 1908 was passed in 1908, and specified a capital in the Yass-Canberra...

Reviewer notes: 

## h04 / candidate_v1 / held_out

Claim: Canberra is the capital of Australia.

Reference: **SUPPORTED** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Canberra capital Australia", "\"Canberra\""]. Candidates: 24. Embedding status: healthy. Total: 2622.40 ms.

Search results: [{"query": "Canberra capital Australia", "titles": ["Canberra", "Australian Capital Territory", "List of Australian capital cities"]}, {"query": "\"Canberra\"", "titles": ["Canberra", "Martin B-57 Canberra", "The Canberra Times"]}]

Source: [Canberra](https://en.wikipedia.org/wiki/Canberra); embedding relevance=0.9200; E=0.994557; C=0.000501; N=0.004941.

> Canberra (  KAN-brə; Ngunawal: Kanbarra) is the capital city of Australia and the largest population centre in the Australian Capital Territory.

Source: [Australian Capital Territory](https://en.wikipedia.org/wiki/Australian_Capital_Territory); embedding relevance=0.8592; E=0.994707; C=0.000541; N=0.004752.

> Canberra, the capital city of Australia, is situated within the territory and is the territory's primate city.

Source: [Canberra](https://en.wikipedia.org/wiki/Canberra); embedding relevance=0.8038; E=0.010690; C=0.000320; N=0.988990.

> The capital city was founded and formally named as Canberra in 1913.

Reviewer notes: 

## h05 / baseline / held_out

Claim: Octopuses have three hearts.

Reference: **SUPPORTED** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Octopuses three hearts"]. Candidates: 2. Embedding status: healthy. Total: 1126.02 ms.

Search results: [{"query": "Octopuses three hearts", "titles": ["Octopus", "Common octopus", "Blue-ringed octopus"]}]

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7041; E=0.000651; C=0.016540; N=0.982809.

> An octopus (pl.: octopuses or octopodes) is a soft-bodied, eight-limbed mollusc of the order Octopoda (, ok-TOP-ə-də).

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.6493; E=0.000359; C=0.005590; N=0.994051.

> Octopuses have a complex nervous system and excellent sight, and are among the most intelligent and behaviourally diverse invertebrates.

Reviewer notes: 

## h05 / candidate_v1 / held_out

Claim: Octopuses have three hearts.

Reference: **SUPPORTED** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `conflicting_evidence`. Matches reference expectation: False.

Queries: ["Octopuses three hearts", "\"Octopuses\""]. Candidates: 24. Embedding status: healthy. Total: 2084.92 ms.

Search results: [{"query": "Octopuses three hearts", "titles": ["Octopus", "Common octopus", "Blue-ringed octopus"]}, {"query": "\"Octopuses\"", "titles": ["Octopus", "Mimic octopus", "Octopus's Garden"]}]

Source: [Common octopus](https://en.wikipedia.org/wiki/Common_octopus); embedding relevance=0.8388; E=0.995537; C=0.000607; N=0.003856.

> The octopus has three hearts, one main two-chambered heart charged with sending oxygenated blood to the body and two smaller branchial hearts, one next to each set of gills.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7843; E=0.995485; C=0.000950; N=0.003565.

> Octopuses have a closed circulatory system, in which the blood remains inside blood vessels. They have three hearts; a systemic or main heart that circulates blood around the body and two branchial or gill hearts that pump it through the two gills.

Source: [Common octopus](https://en.wikipedia.org/wiki/Common_octopus); embedding relevance=0.7456; E=0.001847; C=0.993893; N=0.004260.

> The two brachial hearts of the octopus pump blood from the veins through the gill capillaries.

Reviewer notes: 

## h06 / baseline / held_out

Claim: Voyager 1 launched in 1977.

Reference: **SUPPORTED** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Voyager launched"]. Candidates: 2. Embedding status: healthy. Total: 1258.03 ms.

Search results: [{"query": "Voyager launched", "titles": ["Voyager 1", "Voyager Golden Record", "Voyager 2"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8445; E=0.993272; C=0.000443; N=0.006285.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.7464; E=0.002231; C=0.023910; N=0.973860.

> It was launched 16 days after its twin, Voyager 2.

Reviewer notes: 

## h06 / candidate_v1 / held_out

Claim: Voyager 1 launched in 1977.

Reference: **SUPPORTED** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Voyager launched", "\"Voyager 1\""]. Candidates: 24. Embedding status: healthy. Total: 2116.04 ms.

Search results: [{"query": "Voyager launched", "titles": ["Voyager 1", "Voyager Golden Record", "Voyager 2"]}, {"query": "\"Voyager 1\"", "titles": ["Voyager 1", "Voyager program", "Pale Blue Dot"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8569; E=0.974293; C=0.001332; N=0.024375.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere. It was launched 16 days after its twin, Voyager 2.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8520; E=0.991444; C=0.000613; N=0.007942.

> The Voyager 1 probe was launched on September 5, 1977, from Launch Complex 41 at the Cape Canaveral Air Force Station, aboard a Titan IIIE launch vehicle.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8445; E=0.993272; C=0.000443; N=0.006285.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere.

Reviewer notes: 

## h07 / baseline / held_out

Claim: The Atacama Desert is in Chile.

Reference: **SUPPORTED** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Atacama Desert Chile"]. Candidates: 2. Embedding status: healthy. Total: 1034.47 ms.

Search results: [{"query": "Atacama Desert Chile", "titles": ["Atacama Desert", "Atacama Giant", "Atacama people"]}]

Source: [Atacama Giant](https://en.wikipedia.org/wiki/Atacama_Giant); embedding relevance=0.7398; E=0.952663; C=0.005563; N=0.041774.

> The Atacama Giant (Spanish: Gigante de Atacama) is an anthropomorphic geoglyph on the Cerro Unita area of the Atacama Desert, Chile.

Source: [Atacama Giant](https://en.wikipedia.org/wiki/Atacama_Giant); embedding relevance=0.6326; E=0.053941; C=0.006095; N=0.939964.

> The Atacama Giant is one out of nearly 5,000 geoglyphs (ancient artwork that is drawn into the landscape) that have been discovered in the Atacama region in the last three decades.

Reviewer notes: 

## h07 / candidate_v1 / held_out

Claim: The Atacama Desert is in Chile.

Reference: **SUPPORTED** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Atacama Desert Chile", "\"Atacama Desert\""]. Candidates: 22. Embedding status: healthy. Total: 2422.26 ms.

Search results: [{"query": "Atacama Desert Chile", "titles": ["Atacama Desert", "Atacama Giant", "Atacama people"]}, {"query": "\"Atacama Desert\"", "titles": ["Atacama Desert", "Desierto de Atacama Airport", "Imilac"]}]

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.8638; E=0.970822; C=0.001928; N=0.027251.

> The Atacama Desert is in the top three tourist locations in Chile.

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.8613; E=0.781023; C=0.155528; N=0.063449.

> The Atacama Desert (Spanish: Desierto de Atacama [ataˈkama]) is a desert plateau on the Pacific coast of South America, stretching along a 1,600-kilometre-long (1,000-mile) strip of land in northern Chile, west of the Andes.

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.8353; E=0.984431; C=0.001817; N=0.013752.

> The Atacama Desert (Spanish: Desierto de Atacama [ataˈkama]) is a desert plateau on the Pacific coast of South America, stretching along a 1,600-kilometre-long (1,000-mile) strip of land in northern Chile, west of the Andes. It covers an area of 105,000 km2 (41,000 mi2), rising to 128,000 km2 (49,000 mi2) if the barren lower slopes of the Andes are included.

Reviewer notes: 

## h08 / baseline / held_out

Claim: The Battle of Hastings took place in 1066.

Reference: **SUPPORTED** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Battle Hastings took place"]. Candidates: 2. Embedding status: healthy. Total: 1334.63 ms.

Search results: [{"query": "Battle Hastings took place", "titles": ["Battle of Hastings", "Battle of Hastings (disambiguation)", "Battle of Hastings reenactment"]}]

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8671; E=0.996252; C=0.000710; N=0.003039.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.7217; E=0.010779; C=0.001290; N=0.987931.

> It took place approximately 7 mi (11 km) northwest of Hastings, close to the present-day town of Battle, East Sussex, and was a decisive Norman victory.

Reviewer notes: 

## h08 / candidate_v1 / held_out

Claim: The Battle of Hastings took place in 1066.

Reference: **SUPPORTED** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Battle Hastings took place", "\"Battle of Hastings\""]. Candidates: 12. Embedding status: healthy. Total: 1751.62 ms.

Search results: [{"query": "Battle Hastings took place", "titles": ["Battle of Hastings", "Battle of Hastings (disambiguation)", "Battle of Hastings reenactment"]}, {"query": "\"Battle of Hastings\"", "titles": ["Battle of Hastings", "The Battle of Hastings (album)", "Harold Godwinson"]}]

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8841; E=0.995294; C=0.001045; N=0.003661.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England. It took place approximately 7 mi (11 km) northwest of Hastings, close to the present-day town of Battle, East Sussex, and was a decisive Norman victory.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8671; E=0.996252; C=0.000710; N=0.003039.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.7481; E=0.002459; C=0.002318; N=0.995223.

> Harold had taken a defensive position at the top of Senlac Hill (present-day Battle, East Sussex), about 6 mi (9.7 km) from William's castle at Hastings.

Reviewer notes: 

## h09 / baseline / held_out

Claim: Niger is a landlocked country.

Reference: **SUPPORTED** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Niger landlocked country"]. Candidates: 2. Embedding status: healthy. Total: 1473.97 ms.

Search results: [{"query": "Niger landlocked country", "titles": ["Landlocked country", "Landlocked developing countries", "Niger"]}]

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.9085; E=0.991906; C=0.000459; N=0.007635.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.6467; E=0.003960; C=0.069236; N=0.926804.

> It covers a land area of almost 1.27 million km2 (490,000 mi2), making it the sixth-largest country in Africa and the second-largest landlocked nation in Africa behind Chad.

Reviewer notes: 

## h09 / candidate_v1 / held_out

Claim: Niger is a landlocked country.

Reference: **SUPPORTED** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: True.

Queries: ["Niger landlocked country", "\"Niger\""]. Candidates: 24. Embedding status: healthy. Total: 2660.21 ms.

Search results: [{"query": "Niger landlocked country", "titles": ["Landlocked country", "Landlocked developing countries", "Niger"]}, {"query": "\"Niger\"", "titles": ["Niger", "Niger–Congo languages", "Niger River"]}]

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.9085; E=0.991906; C=0.000459; N=0.007635.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.8501; E=0.991427; C=0.000597; N=0.007976.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa. It is a unitary state bordered by Libya to the northeast, Chad to the east, Nigeria to the south, Benin and Burkina Faso to the southwest, Mali to the west and Algeria to the northwest.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.8203; E=0.981305; C=0.001399; N=0.017296.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa. It is a unitary state bordered by Libya to the northeast, Chad to the east, Nigeria to the south, Benin and Burkina Faso to the southwest, Mali to the west and Algeria to the northwest. It covers a land area of almost 1.27 million km2 (490,000 mi2), making it the sixth-largest country in Africa and the second-largest landlocked nation in Africa behind Chad.

Reviewer notes: 

## h10 / baseline / held_out

Claim: The Rosetta Stone was discovered in 1899.

Reference: **CONTRADICTED** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Rosetta Stone discovered"]. Candidates: 2. Embedding status: healthy. Total: 214.86 ms.

Search results: [{"query": "Rosetta Stone discovered", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Rosetta Stone decree"]}]

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7524; E=0.000151; C=0.962905; N=0.036945.

> The Rosetta Stone is a stele of granodiorite inscribed with three versions of a decree issued in 196 BC during the Ptolemaic dynasty of Egypt, on behalf of King Ptolemy V Epiphanes.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.5620; E=0.000220; C=0.003261; N=0.996519.

> The decree has only minor differences across the three versions, making the Rosetta Stone key to deciphering the Egyptian scripts.

Reviewer notes: 

## h10 / candidate_v1 / held_out

Claim: The Rosetta Stone was discovered in 1899.

Reference: **CONTRADICTED** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Rosetta Stone discovered", "\"Rosetta Stone\""]. Candidates: 24. Embedding status: healthy. Total: 224.98 ms.

Search results: [{"query": "Rosetta Stone discovered", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Rosetta Stone decree"]}, {"query": "\"Rosetta Stone\"", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Double Dragon 3: The Rosetta Stone"]}]

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7349; E=0.000244; C=0.998830; N=0.000925.

> The discovery of the Rosetta Stone in 1799 provided critical missing information, gradually revealed by a succession of scholars, that eventually allowed Jean-François Champollion to solve the puzzle that Kircher had called the riddle of the Sphinx.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7293; E=0.002693; C=0.921825; N=0.075482.

> The Rosetta Stone is listed as "a stone of black granodiorite, bearing three inscriptions ... found at Rosetta" in a contemporary catalogue of the artefacts discovered by the French expedition and surrendered to British troops in 1801. At some period after its arrival in London, the inscriptions were coloured in white chalk to make them more legible, and the remaining surface was covered with a layer of carnauba wax designed to protect it from visitors' fingers. This gave a dark colour to the stone that led to its mistaken identification as black basalt. These additions were removed when the stone was cleaned in 1999, revealing the original dark grey tint of the rock, the sparkle of its crystalline structure, and a pink vein running across the top left corner.

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.7291; E=0.000586; C=0.988210; N=0.011204.

> The Rosetta Stone is listed as "a stone of black granodiorite, bearing three inscriptions ... found at Rosetta" in a contemporary catalogue of the artefacts discovered by the French expedition and surrendered to British troops in 1801. At some period after its arrival in London, the inscriptions were coloured in white chalk to make them more legible, and the remaining surface was covered with a layer of carnauba wax designed to protect it from visitors' fingers. This gave a dark colour to the stone that led to its mistaken identification as black basalt.

Reviewer notes: 

## h11 / baseline / held_out

Claim: Ada Lovelace was born in 1915.

Reference: **CONTRADICTED** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Ada Lovelace born"]. Candidates: 2. Embedding status: healthy. Total: 123.53 ms.

Search results: [{"query": "Ada Lovelace born", "titles": ["Ada Lovelace", "Linda Lovelace", "William King-Noel, 1st Earl of Lovelace"]}]

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.6840; E=0.000563; C=0.016588; N=0.982850.

> The name Lovelace was chosen because Ada was descended from the extinct Baron Lovelaces.

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.5086; E=0.005210; C=0.006911; N=0.987879.

> Lord Byron separated from his wife a month after Ada was born, and died when she was eight.

Reviewer notes: 

## h11 / candidate_v1 / held_out

Claim: Ada Lovelace was born in 1915.

Reference: **CONTRADICTED** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Ada Lovelace born", "\"Ada Lovelace\""]. Candidates: 24. Embedding status: healthy. Total: 168.58 ms.

Search results: [{"query": "Ada Lovelace born", "titles": ["Ada Lovelace", "Linda Lovelace", "William King-Noel, 1st Earl of Lovelace"]}, {"query": "\"Ada Lovelace\"", "titles": ["Ada Lovelace Day", "Ada Lovelace", "Ada Lovelace (microarchitecture)"]}]

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.7024; E=0.001320; C=0.050129; N=0.948551.

> The bicentenary of Ada Lovelace's birth was celebrated with a number of events, including:

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.6592; E=0.000207; C=0.998039; N=0.001754.

> Lord Byron separated from his wife a month after Ada was born, and died when she was eight. Although often ill in childhood, Lovelace pursued her studies assiduously. She married William King in 1835.

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.5789; E=0.000193; C=0.989331; N=0.010476.

> They spent their honeymoon at Ashley Combe near Porlock Weir, Somerset, which had been built as a hunting lodge in 1799 and was improved by King in preparation for their honeymoon. It later became their summer retreat and was further improved during this time. From 1845, the family's main house was Horsley Towers, built in the Tudorbethan fashion by the architect of the Houses of Parliament, Charles Barry, and later greatly enlarged to Lovelace's own designs. They had three children: Byron (born 1836); Anne Isabella (called Annabella, born 1837); and Ralph Gordon (born 1839).

Reviewer notes: 

## h12 / baseline / held_out

Claim: Titan is the largest moon in the Solar System.

Reference: **CONTRADICTED** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Titan largest moon Solar System"]. Candidates: 2. Embedding status: healthy. Total: 1318.84 ms.

Search results: [{"query": "Titan largest moon Solar System", "titles": ["Titan (moon)", "Outline of the Solar System", "Moons of Saturn"]}]

Source: [Titan (moon)](https://en.wikipedia.org/wiki/Titan_%28moon%29); embedding relevance=0.9233; E=0.318111; C=0.565702; N=0.116187.

> Titan is the largest moon of Saturn and the second largest in the Solar System.

Source: [Titan (moon)](https://en.wikipedia.org/wiki/Titan_%28moon%29); embedding relevance=0.8120; E=0.001864; C=0.993982; N=0.004154.

> It is the second-largest moon in the Solar System after Jupiter's Ganymede, and is larger than Mercury, and yet Titan is only 40% as massive as Mercury, because Mercury is mainly iron and rock, whereas Titan is mostly ice, which is less dense.

Reviewer notes: 

## h12 / candidate_v1 / held_out

Claim: Titan is the largest moon in the Solar System.

Reference: **CONTRADICTED** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Titan largest moon Solar System", "\"Titan\""]. Candidates: 24. Embedding status: healthy. Total: 2344.02 ms.

Search results: [{"query": "Titan largest moon Solar System", "titles": ["Titan (moon)", "Outline of the Solar System", "Moons of Saturn"]}, {"query": "\"Titan\"", "titles": ["Attack on Titan", "Titan (moon)", "Titan Company"]}]

Source: [Titan (moon)](https://en.wikipedia.org/wiki/Titan_%28moon%29); embedding relevance=0.9233; E=0.318111; C=0.565702; N=0.116187.

> Titan is the largest moon of Saturn and the second largest in the Solar System.

Source: [Titan (moon)](https://en.wikipedia.org/wiki/Titan_%28moon%29); embedding relevance=0.8802; E=0.902369; C=0.018066; N=0.079565.

> Before the arrival of Voyager 1 in 1980, Titan was thought to be slightly larger than Ganymede, which has a diameter of 5,268.2 km (3,273.5 mi), and thus the largest moon in the Solar System.

Source: [Titan (moon)](https://en.wikipedia.org/wiki/Titan_%28moon%29); embedding relevance=0.8675; E=0.346625; C=0.543125; N=0.110250.

> Titan is the largest moon of Saturn and the second largest in the Solar System. It is the only moon that is known to have a dense atmosphere (denser than that of Earth), and is the only known object in the Solar System besides Earth with clear evidence of stable bodies of surface liquid.

Reviewer notes: 

## h13 / baseline / held_out

Claim: Sydney is the capital of Australia.

Reference: **CONTRADICTED** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **SUPPORTED**; reason: `decisive_entailment`. Matches reference expectation: False.

Queries: ["Sydney capital Australia"]. Candidates: 2. Embedding status: healthy. Total: 1163.81 ms.

Search results: [{"query": "Sydney capital Australia", "titles": ["Sydney", "List of Australian capital cities", "Greater Sydney"]}]

Source: [Sydney](https://en.wikipedia.org/wiki/Sydney); embedding relevance=0.9431; E=0.865439; C=0.047063; N=0.087498.

> Sydney is the capital of the state of New South Wales and the largest city in Australia.

Source: [Sydney](https://en.wikipedia.org/wiki/Sydney); embedding relevance=0.5708; E=0.007380; C=0.005777; N=0.986843.

> During his first Pacific voyage in 1770, James Cook charted the eastern coast of Australia, making landfall at Botany Bay.

Reviewer notes: 

## h13 / candidate_v1 / held_out

Claim: Sydney is the capital of Australia.

Reference: **CONTRADICTED** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Sydney capital Australia", "\"Sydney\""]. Candidates: 19. Embedding status: healthy. Total: 2026.21 ms.

Search results: [{"query": "Sydney capital Australia", "titles": ["Sydney", "List of Australian capital cities", "Greater Sydney"]}, {"query": "\"Sydney\"", "titles": ["Sydney", "Sydney Opera House", "The Sydney Morning Herald"]}]

Source: [Sydney](https://en.wikipedia.org/wiki/Sydney); embedding relevance=0.9431; E=0.865439; C=0.047063; N=0.087498.

> Sydney is the capital of the state of New South Wales and the largest city in Australia.

Source: [Sydney](https://en.wikipedia.org/wiki/Sydney); embedding relevance=0.8544; E=0.862779; C=0.014189; N=0.123032.

> When the six colonies federated on 1 January 1901, Sydney became the capital of the State of New South Wales.

Source: [List of Australian capital cities](https://en.wikipedia.org/wiki/List_of_Australian_capital_cities); embedding relevance=0.7259; E=0.011495; C=0.966003; N=0.022502.

> Section 125 of the Constitution of Australia specified that the seat of the national government, that is, the national capital, would be in its own territory within New South Wales, at least 100 miles (161 km) from Sydney.

Reviewer notes: 

## h14 / baseline / held_out

Claim: Octopuses have eight hearts.

Reference: **CONTRADICTED** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Octopuses eight hearts"]. Candidates: 2. Embedding status: healthy. Total: 1263.03 ms.

Search results: [{"query": "Octopuses eight hearts", "titles": ["Octopus", "Octopodiformes", "Red Octopus"]}]

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7342; E=0.085602; C=0.449296; N=0.465102.

> An octopus (pl.: octopuses or octopodes) is a soft-bodied, eight-limbed mollusc of the order Octopoda (, ok-TOP-ə-də).

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7180; E=0.009784; C=0.843550; N=0.146666.

> Like other cephalopods, an octopus is bilaterally symmetric with two eyes and a beaked mouth at the centre point of the eight limbs.

Reviewer notes: 

## h14 / candidate_v1 / held_out

Claim: Octopuses have eight hearts.

Reference: **CONTRADICTED** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: True.

Queries: ["Octopuses eight hearts", "\"Octopuses\""]. Candidates: 24. Embedding status: healthy. Total: 681.61 ms.

Search results: [{"query": "Octopuses eight hearts", "titles": ["Octopus", "Octopodiformes", "Red Octopus"]}, {"query": "\"Octopuses\"", "titles": ["Octopus", "Mimic octopus", "Octopus's Garden"]}]

Source: [Octopodiformes](https://en.wikipedia.org/wiki/Octopodiformes); embedding relevance=0.8460; E=0.000386; C=0.998320; N=0.001294.

> Octopuses have three functioning hearts with different purposes.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7398; E=0.000400; C=0.998470; N=0.001130.

> Octopuses have a closed circulatory system, in which the blood remains inside blood vessels. They have three hearts; a systemic or main heart that circulates blood around the body and two branchial or gill hearts that pump it through the two gills.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7074; E=0.001352; C=0.787304; N=0.211345.

> The octopus has two nephridia (equivalent to vertebrate kidneys) that are associated with the branchial hearts; these and their associated ducts connect the pericardial cavities with the mantle cavity.

Reviewer notes: 

## h15 / baseline / held_out

Claim: Voyager 1 launched in 1987.

Reference: **CONTRADICTED** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Voyager launched"]. Candidates: 2. Embedding status: healthy. Total: 196.53 ms.

Search results: [{"query": "Voyager launched", "titles": ["Voyager 1", "Voyager Golden Record", "Voyager 2"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8124; E=0.000345; C=0.998247; N=0.001409.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.7333; E=0.002720; C=0.046819; N=0.950461.

> It was launched 16 days after its twin, Voyager 2.

Reviewer notes: 

## h15 / candidate_v1 / held_out

Claim: Voyager 1 launched in 1987.

Reference: **CONTRADICTED** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Voyager launched", "\"Voyager 1\""]. Candidates: 24. Embedding status: healthy. Total: 131.24 ms.

Search results: [{"query": "Voyager launched", "titles": ["Voyager 1", "Voyager Golden Record", "Voyager 2"]}, {"query": "\"Voyager 1\"", "titles": ["Voyager 1", "Voyager program", "Pale Blue Dot"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8124; E=0.000345; C=0.998247; N=0.001409.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8093; E=0.000146; C=0.998404; N=0.001450.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere. It was launched 16 days after its twin, Voyager 2.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.7947; E=0.000168; C=0.998426; N=0.001405.

> Voyager 1 is a space probe launched by NASA on September 5, 1977, as part of the Voyager program, to study the outer Solar System and the interstellar space beyond the Sun's heliosphere. It was launched 16 days after its twin, Voyager 2. It communicates through the NASA Deep Space Network (DSN) to receive routine commands and to transmit data to Earth.

Reviewer notes: 

## h16 / baseline / held_out

Claim: The Atacama Desert is in Egypt.

Reference: **CONTRADICTED** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: True.

Queries: ["Atacama Desert Egypt"]. Candidates: 1. Embedding status: healthy. Total: 1111.34 ms.

Search results: [{"query": "Atacama Desert Egypt", "titles": ["Libyan desert glass", "Desert glass", "4 Deserts"]}]

Source: [Desert glass](https://en.wikipedia.org/wiki/Desert_glass); embedding relevance=0.5142; E=0.002592; C=0.989730; N=0.007678.

> Desert glass may refer to: Libyan desert glass, in Egypt and Libya Atacama desert glass, in Chile Edeowie glass, in South Australia Darwin glass, in West Coast, Tasmania Fulgurite, lumps of glass formed by lightning Trinitite, a more specialised subclass is that formed during a nuclear explosion

Reviewer notes: 

## h16 / candidate_v1 / held_out

Claim: The Atacama Desert is in Egypt.

Reference: **CONTRADICTED** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `hedged_or_conditional_source`. Matches reference expectation: False.

Queries: ["Atacama Desert Egypt", "\"Atacama Desert\""]. Candidates: 24. Embedding status: healthy. Total: 791.11 ms.

Search results: [{"query": "Atacama Desert Egypt", "titles": ["Libyan desert glass", "Desert glass", "4 Deserts"]}, {"query": "\"Atacama Desert\"", "titles": ["Atacama Desert", "Desierto de Atacama Airport", "Imilac"]}]

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.7596; E=0.000322; C=0.998027; N=0.001651.

> The Atacama Desert (Spanish: Desierto de Atacama [ataˈkama]) is a desert plateau on the Pacific coast of South America, stretching along a 1,600-kilometre-long (1,000-mile) strip of land in northern Chile, west of the Andes.

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.7297; E=0.000364; C=0.997261; N=0.002375.

> The Atacama Desert (Spanish: Desierto de Atacama [ataˈkama]) is a desert plateau on the Pacific coast of South America, stretching along a 1,600-kilometre-long (1,000-mile) strip of land in northern Chile, west of the Andes. It covers an area of 105,000 km2 (41,000 mi2), rising to 128,000 km2 (49,000 mi2) if the barren lower slopes of the Andes are included.

Source: [Atacama Desert](https://en.wikipedia.org/wiki/Atacama_Desert); embedding relevance=0.7262; E=0.000516; C=0.989851; N=0.009633.

> The Atacama is the driest non-polar desert in the world and the largest fog desert on Earth.

Reviewer notes: 

## h17 / baseline / held_out

Claim: The Battle of Hastings took place in 1966.

Reference: **CONTRADICTED** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: True.

Queries: ["Battle Hastings took place"]. Candidates: 2. Embedding status: healthy. Total: 164.89 ms.

Search results: [{"query": "Battle Hastings took place", "titles": ["Battle of Hastings", "Battle of Hastings (disambiguation)", "Battle of Hastings reenactment"]}]

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8223; E=0.000141; C=0.999307; N=0.000552.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.7445; E=0.000909; C=0.066652; N=0.932439.

> It took place approximately 7 mi (11 km) northwest of Hastings, close to the present-day town of Battle, East Sussex, and was a decisive Norman victory.

Reviewer notes: 

## h17 / candidate_v1 / held_out

Claim: The Battle of Hastings took place in 1966.

Reference: **CONTRADICTED** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **CONTRADICTED**; reason: `decisive_contradiction`. Matches reference expectation: True.

Queries: ["Battle Hastings took place", "\"Battle of Hastings\""]. Candidates: 12. Embedding status: healthy. Total: 230.98 ms.

Search results: [{"query": "Battle Hastings took place", "titles": ["Battle of Hastings", "Battle of Hastings (disambiguation)", "Battle of Hastings reenactment"]}, {"query": "\"Battle of Hastings\"", "titles": ["Battle of Hastings", "The Battle of Hastings (album)", "Harold Godwinson"]}]

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8345; E=0.000147; C=0.998536; N=0.001317.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England. It took place approximately 7 mi (11 km) northwest of Hastings, close to the present-day town of Battle, East Sussex, and was a decisive Norman victory.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.8223; E=0.000141; C=0.999307; N=0.000552.

> The Battle of Hastings was fought on 14 October 1066 between the Norman-French army of William, Duke of Normandy, and an English army under the Anglo-Saxon King Harold Godwinson, beginning the Norman Conquest of England.

Source: [Battle of Hastings](https://en.wikipedia.org/wiki/Battle_of_Hastings); embedding relevance=0.7553; E=0.000611; C=0.010390; N=0.989000.

> The battle took place 7 mi (11 km) north of Hastings at the present-day town of Battle, between two hills – Caldbec Hill to the north and Telham Hill to the south.

Reviewer notes: 

## h18 / baseline / held_out

Claim: Niger has a coastline on the Atlantic Ocean.

Reference: **CONTRADICTED** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Niger coastline Atlantic Ocean"]. Candidates: 2. Embedding status: healthy. Total: 1440.03 ms.

Search results: [{"query": "Niger coastline Atlantic Ocean", "titles": ["Gulf of Guinea", "Landlocked country", "Anchoa mitchilli"]}]

Source: [Gulf of Guinea](https://en.wikipedia.org/wiki/Gulf_of_Guinea); embedding relevance=0.7029; E=0.002201; C=0.849016; N=0.148783.

> The coastline on the gulf includes the Bight of Benin and the Bight of Bonny.

Source: [Gulf of Guinea](https://en.wikipedia.org/wiki/Gulf_of_Guinea); embedding relevance=0.6847; E=0.004031; C=0.878169; N=0.117800.

> The Gulf of Guinea (French: Golfe de Guinée; Spanish: Golfo de Guinea; Portuguese: Golfo da Guiné) is the northeasternmost part of the tropical Atlantic Ocean from Cape Lopez in Gabon, north and west to Cape Palmas in Liberia.

Reviewer notes: 

## h18 / candidate_v1 / held_out

Claim: Niger has a coastline on the Atlantic Ocean.

Reference: **CONTRADICTED** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: False.

Queries: ["Niger coastline Atlantic Ocean", "\"Niger\""]. Candidates: 24. Embedding status: healthy. Total: 1338.34 ms.

Search results: [{"query": "Niger coastline Atlantic Ocean", "titles": ["Gulf of Guinea", "Landlocked country", "Anchoa mitchilli"]}, {"query": "\"Niger\"", "titles": ["Niger", "Niger–Congo languages", "Niger River"]}]

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.8029; E=0.001742; C=0.857233; N=0.141026.

> Niger is a landlocked nation in West Africa along the border between the Sahara and Sub-Saharan regions.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7909; E=0.000537; C=0.982822; N=0.016641.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7799; E=0.000940; C=0.006643; N=0.992417.

> Niger is a landlocked nation in West Africa along the border between the Sahara and Sub-Saharan regions. It borders Nigeria and Benin to the south, Burkina Faso and Mali to the west, Algeria and Libya to the north and Chad to the east. It lies between latitudes 11° and 24°N, and longitudes 0° and 16°E. Its area is 1.267 million km2 (489,191 mi2) of which 300 square kilometres (116 sq mi) is water.

Reviewer notes: 

## h19 / baseline / held_out

Claim: The Rosetta Stone may have a hidden chamber.

Reference: **INSUFFICIENT_EVIDENCE** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Rosetta Stone may hidden chamber"]. Candidates: 2. Embedding status: healthy. Total: 1104.43 ms.

Search results: [{"query": "Rosetta Stone may hidden chamber", "titles": ["Challenge of the Ancient Empires!", "The Holocaust", "Michael Jackson"]}]

Source: [Challenge of the Ancient Empires!](https://en.wikipedia.org/wiki/Challenge_of_the_Ancient_Empires%21); embedding relevance=0.6406; E=0.019488; C=0.009904; N=0.970607.

> For example, the Egyptian cavern features decorations of hieroglyphs and mummies and will contain artifacts like the sphinx or the Rosetta Stone.

Source: [Challenge of the Ancient Empires!](https://en.wikipedia.org/wiki/Challenge_of_the_Ancient_Empires%21); embedding relevance=0.5216; E=0.003218; C=0.006334; N=0.990448.

> is to collect the hidden treasures from caverns in 4 different regions of the world: Greece and Rome, Egypt, India and China, and the Near East.

Reviewer notes: 

## h19 / candidate_v1 / held_out

Claim: The Rosetta Stone may have a hidden chamber.

Reference: **INSUFFICIENT_EVIDENCE** — [rosetta](https://www.britishmuseum.org/sites/default/files/2023-11/Room-4-Touch-Tour-Guide.pdf). The Rosetta Stone was discovered in 1799.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Rosetta Stone may hidden chamber", "\"Rosetta Stone\""]. Candidates: 24. Embedding status: healthy. Total: 699.21 ms.

Search results: [{"query": "Rosetta Stone may hidden chamber", "titles": ["Challenge of the Ancient Empires!", "The Holocaust", "Michael Jackson"]}, {"query": "\"Rosetta Stone\"", "titles": ["Rosetta Stone", "Rosetta Stone (software)", "Double Dragon 3: The Rosetta Stone"]}]

Source: [Rosetta Stone](https://en.wikipedia.org/wiki/Rosetta_Stone); embedding relevance=0.5351; E=0.012857; C=0.007666; N=0.979476.

> In a much more detailed account, Edward Daniel Clarke stated that a French "officer and member of the Institute" had taken him, his student John Cripps, and Hamilton secretly into the back streets behind Menou's residence and revealed the stone hidden under protective carpets among Menou's baggage.

Reviewer notes: 

## h20 / baseline / held_out

Claim: Ada Lovelace probably preferred blue ink.

Reference: **INSUFFICIENT_EVIDENCE** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Ada Lovelace probably preferred blue ink"]. Candidates: 2. Embedding status: healthy. Total: 1509.02 ms.

Search results: [{"query": "Ada Lovelace probably preferred blue ink", "titles": ["Steampunk", "List of stock characters"]}]

Source: [Steampunk](https://en.wikipedia.org/wiki/Steampunk); embedding relevance=0.4141; E=0.002676; C=0.110113; N=0.887212.

> Steampunk works are often set in an alternative history of the Victorian era and the Belle Époque, or the American frontier where steam power remains in mainstream use, or in a fantasy world that similarly employs steam power.

Source: [Steampunk](https://en.wikipedia.org/wiki/Steampunk); embedding relevance=0.3847; E=0.004380; C=0.311237; N=0.684383.

> Steampunk is a subgenre of science fiction that incorporates retro-futuristic technology and aesthetics prominently inspired by 19th-century industrial steam-powered machinery and design.

Reviewer notes: 

## h20 / candidate_v1 / held_out

Claim: Ada Lovelace probably preferred blue ink.

Reference: **INSUFFICIENT_EVIDENCE** — [ada](https://blog.sciencemuseum.org.uk/ada-lovelace-visionary-of-the-computer-age/). Ada Lovelace was born on 10 December 1815.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Ada Lovelace probably preferred blue ink", "\"Ada Lovelace\""]. Candidates: 24. Embedding status: healthy. Total: 178.86 ms.

Search results: [{"query": "Ada Lovelace probably preferred blue ink", "titles": ["Steampunk", "List of stock characters"]}, {"query": "\"Ada Lovelace\"", "titles": ["Ada Lovelace Day", "Ada Lovelace", "Ada Lovelace (microarchitecture)"]}]

Source: [Ada Lovelace](https://en.wikipedia.org/wiki/Ada_Lovelace); embedding relevance=0.5113; E=0.012311; C=0.096561; N=0.891128.

> Blue plaques are at Mallory Park and St James's Square.

Reviewer notes: 

## h21 / baseline / held_out

Claim: Ganymede will host a permanent human base in 2040.

Reference: **INSUFFICIENT_EVIDENCE** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Ganymede will host permanent human base"]. Candidates: 2. Embedding status: healthy. Total: 1327.01 ms.

Search results: [{"query": "Ganymede will host permanent human base", "titles": ["Space colonization", "Timeline of the far future", "Planetary habitability in the Solar System"]}]

Source: [Space colonization](https://en.wikipedia.org/wiki/Space_colonization); embedding relevance=0.6138; E=0.000267; C=0.024023; N=0.975711.

> The concept, in its broadest sense, has been applied to any permanent human presence in space, such as a space habitat or other extraterrestrial settlements.

Source: [Space colonization](https://en.wikipedia.org/wiki/Space_colonization); embedding relevance=0.4727; E=0.000376; C=0.121220; N=0.878404.

> To date, no permanent space settlement other than temporary space habitats have been established, nor has any extraterrestrial territory or land been internationally claimed.

Reviewer notes: 

## h21 / candidate_v1 / held_out

Claim: Ganymede will host a permanent human base in 2040.

Reference: **INSUFFICIENT_EVIDENCE** — [ganymede](https://science.nasa.gov/jupiter/jupiter-moons/ganymede/facts/). Ganymede is the largest moon in the Solar System; Titan is not.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Ganymede will host permanent human base", "\"Ganymede\""]. Candidates: 24. Embedding status: healthy. Total: 417.17 ms.

Search results: [{"query": "Ganymede will host permanent human base", "titles": ["Space colonization", "Timeline of the far future", "Planetary habitability in the Solar System"]}, {"query": "\"Ganymede\"", "titles": ["Ganymede (moon)", "Ganymede (mythology)", "Galilean moons"]}]

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.6063; E=0.000911; C=0.096499; N=0.902590.

> The Galileo craft made six close flybys of Ganymede from 1995 to 2000 (G1, G2, G7, G8, G28 and G29) and discovered that Ganymede has a permanent (intrinsic) magnetic moment independent of the Jovian magnetic field.

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.5610; E=0.000403; C=0.014721; N=0.984876.

> The permanent magnetic moment carves a part of space around Ganymede, creating a tiny magnetosphere embedded inside that of Jupiter; it is the only moon in the Solar System known to possess the feature. Its diameter is 4–5 Ganymede radii.

Source: [Ganymede (moon)](https://en.wikipedia.org/wiki/Ganymede_%28moon%29); embedding relevance=0.5544; E=0.000486; C=0.025699; N=0.973814.

> The permanent magnetic moment carves a part of space around Ganymede, creating a tiny magnetosphere embedded inside that of Jupiter; it is the only moon in the Solar System known to possess the feature.

Reviewer notes: 

## h22 / baseline / held_out

Claim: Canberra has exactly 42 underground railway stations.

Reference: **INSUFFICIENT_EVIDENCE** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Canberra exactly underground railway stations"]. Candidates: 2. Embedding status: healthy. Total: 1429.57 ms.

Search results: [{"query": "Canberra exactly underground railway stations", "titles": ["Moscow Metro", "Melbourne", "Old Trafford"]}]

Source: [Moscow Metro](https://en.wikipedia.org/wiki/Moscow_Metro); embedding relevance=0.5776; E=0.000332; C=0.002410; N=0.997257.

> The system is mostly underground, with the deepest section 73 m (240 ft) underground at the Park Pobedy station, one of the world's deepest underground stations.

Source: [Moscow Metro](https://en.wikipedia.org/wiki/Moscow_Metro); embedding relevance=0.5457; E=0.000609; C=0.969030; N=0.030361.

> Opened in 1935 with one 11-kilometre (6.8 mi) line and 13 stations, it was the first underground railway system in the Soviet Union.

Reviewer notes: 

## h22 / candidate_v1 / held_out

Claim: Canberra has exactly 42 underground railway stations.

Reference: **INSUFFICIENT_EVIDENCE** — [canberra](https://www.nca.gov.au/). Canberra is Australia's national capital.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Canberra exactly underground railway stations", "\"Canberra\""]. Candidates: 24. Embedding status: healthy. Total: 1469.42 ms.

Search results: [{"query": "Canberra exactly underground railway stations", "titles": ["Moscow Metro", "Melbourne", "Old Trafford"]}, {"query": "\"Canberra\"", "titles": ["Canberra", "Martin B-57 Canberra", "The Canberra Times"]}]

Source: [Canberra](https://en.wikipedia.org/wiki/Canberra); embedding relevance=0.6971; E=0.000223; C=0.007227; N=0.992550.

> Canberra railway station is in the inner south suburb of Kingston.

Source: [Canberra](https://en.wikipedia.org/wiki/Canberra); embedding relevance=0.6930; E=0.000390; C=0.010158; N=0.989452.

> An interstate NSW TrainLink railway service connects Canberra to Sydney.

Source: [Canberra](https://en.wikipedia.org/wiki/Canberra); embedding relevance=0.6488; E=0.000567; C=0.062342; N=0.937092.

> There are a number of AM and FM stations broadcasting in Canberra (AM/FM Listing).

Reviewer notes: 

## h23 / baseline / held_out

Claim: Octopuses are the most intelligent animals in the ocean.

Reference: **INSUFFICIENT_EVIDENCE** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Octopuses most intelligent animals ocean"]. Candidates: 2. Embedding status: healthy. Total: 1253.23 ms.

Search results: [{"query": "Octopuses most intelligent animals ocean", "titles": ["Octopus", "Cephalopod intelligence", "Atlantic pygmy octopus"]}]

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.8589; E=0.001993; C=0.001624; N=0.996382.

> Octopuses have a complex nervous system and excellent sight, and are among the most intelligent and behaviourally diverse invertebrates.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7691; E=0.000519; C=0.001963; N=0.997518.

> Octopuses inhabit various ocean habitats, including coral reefs, pelagic waters, and the seabed; some live in the intertidal zone and others at abyssal depths.

Reviewer notes: 

## h23 / candidate_v1 / held_out

Claim: Octopuses are the most intelligent animals in the ocean.

Reference: **INSUFFICIENT_EVIDENCE** — [octopus](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives). Octopuses have three hearts; a subjective intelligence ranking is not established.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Octopuses most intelligent animals ocean", "\"Octopuses\""]. Candidates: 24. Embedding status: healthy. Total: 718.76 ms.

Search results: [{"query": "Octopuses most intelligent animals ocean", "titles": ["Octopus", "Cephalopod intelligence", "Atlantic pygmy octopus"]}, {"query": "\"Octopuses\"", "titles": ["Octopus", "Mimic octopus", "Octopus's Garden"]}]

Source: [Cephalopod intelligence](https://en.wikipedia.org/wiki/Cephalopod_intelligence); embedding relevance=0.8145; E=0.005949; C=0.001149; N=0.992902.

> In particular, the Coleoidea subclass (cuttlefish, squid, and octopuses) is thought to contain the most intelligent invertebrates. It is also thought to be an important example of advanced cognitive evolution in animals, though nautilus intelligence is also a subject of growing interest among zoologists.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7725; E=0.004036; C=0.263243; N=0.732721.

> Blue-ringed octopuses rank amongst the most dangerous marine animals; their bites are reported each year across the animals' range from Australia to the eastern Indo-Pacific Ocean.

Source: [Octopus](https://en.wikipedia.org/wiki/Octopus); embedding relevance=0.7534; E=0.001311; C=0.190068; N=0.808622.

> Blue-ringed octopuses rank amongst the most dangerous marine animals; their bites are reported each year across the animals' range from Australia to the eastern Indo-Pacific Ocean. They bite only when provoked or accidentally touched; bites are small and usually painless.

Reviewer notes: 

## h24 / baseline / held_out

Claim: Voyager 1 might return to Earth.

Reference: **INSUFFICIENT_EVIDENCE** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Voyager might return Earth"]. Candidates: 2. Embedding status: healthy. Total: 1402.45 ms.

Search results: [{"query": "Voyager might return Earth", "titles": ["Voyager 1", "Voyager 2", "Non Sequitur (Star Trek: Voyager)"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.7952; E=0.008077; C=0.002728; N=0.989195.

> Voyager 1 is projected to reach a distance of one light day from Earth on November 18, 2026.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.6597; E=0.000913; C=0.000969; N=0.998117.

> Voyager 1 studied the weather, magnetic fields, and rings of the two gas giants and was the first probe to provide detailed images of their moons.

Reviewer notes: 

## h24 / candidate_v1 / held_out

Claim: Voyager 1 might return to Earth.

Reference: **INSUFFICIENT_EVIDENCE** — [voyager](https://science.nasa.gov/mission/voyager/voyager-1/). Voyager 1 launched in 1977; the cited source does not establish a future return to Earth.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Voyager might return Earth", "\"Voyager 1\""]. Candidates: 24. Embedding status: healthy. Total: 1209.80 ms.

Search results: [{"query": "Voyager might return Earth", "titles": ["Voyager 1", "Voyager 2", "Non Sequitur (Star Trek: Voyager)"]}, {"query": "\"Voyager 1\"", "titles": ["Voyager 1", "Voyager program", "Pale Blue Dot"]}]

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.8081; E=0.305767; C=0.019245; N=0.674989.

> Voyager 1's extended mission is expected to continue to return scientific data for several more years.

Source: [Voyager 1](https://en.wikipedia.org/wiki/Voyager_1); embedding relevance=0.7835; E=0.204036; C=0.071090; N=0.724875.

> Voyager 1's extended mission is expected to continue to return scientific data for several more years. Its radioisotope thermoelectric generators (RTGs) may supply enough electric power to return engineering data until 2036.

Reviewer notes: 

## h25 / baseline / held_out

Claim: The Atacama Desert is in Chile and contains exactly 42 pyramids.

Reference: **INSUFFICIENT_EVIDENCE** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Atacama Desert Chile contains exactly pyramids"]. Candidates: 2. Embedding status: healthy. Total: 1248.89 ms.

Search results: [{"query": "Atacama Desert Chile contains exactly pyramids", "titles": ["Mummy", "Harmful algal bloom"]}]

Source: [Mummy](https://en.wikipedia.org/wiki/Mummy); embedding relevance=0.4474; E=0.000259; C=0.072321; N=0.927419.

> The earliest discovered evidence of deliberate mummification in human cultures now extends to approximately 10,000 BC and is documented to have existed across Southeast Asia, China, New Guinea, and Australia in burials discovered there, and is prompting research to...

Source: [Mummy](https://en.wikipedia.org/wiki/Mummy); embedding relevance=0.4167; E=0.000384; C=0.019459; N=0.980157.

> A mummy is a dead human or an animal whose soft tissues and organs have been preserved by either intentional or accidental exposure to chemicals, extreme cold, very low humidity, or lack of air, so that the recovered body does not decay further if kept in cool and dry conditions.

Reviewer notes: 

## h25 / candidate_v1 / held_out

Claim: The Atacama Desert is in Chile and contains exactly 42 pyramids.

Reference: **INSUFFICIENT_EVIDENCE** — [atacama](https://www.eso.org/public/blog/alien-worlds-on-earth/). The Atacama Desert is in northern Chile; no exact pyramid inventory is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `all_evidence_rejected`. Matches reference expectation: True.

Queries: ["Atacama Desert Chile contains exactly pyramids", "\"Atacama Desert\""]. Candidates: 16. Embedding status: healthy. Total: 606.08 ms.

Search results: [{"query": "Atacama Desert Chile contains exactly pyramids", "titles": ["Mummy", "Harmful algal bloom"]}, {"query": "\"Atacama Desert\"", "titles": ["Atacama Desert", "Desierto de Atacama Airport", "Imilac"]}]

No evidence passed selection; no fabricated NLI scores.

Reviewer notes: 

## h26 / baseline / held_out

Claim: The Battle of Hastings happened in 1066 because of a secret treaty with China.

Reference: **INSUFFICIENT_EVIDENCE** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Battle Hastings happened because secret treaty China"]. Candidates: 2. Embedding status: healthy. Total: 1817.45 ms.

Search results: [{"query": "Battle Hastings happened because secret treaty China", "titles": ["Second Sino-Japanese War", "Christmas truce", "Korean War"]}]

Source: [Korean War](https://en.wikipedia.org/wiki/Korean_War); embedding relevance=0.5432; E=0.000471; C=0.922280; N=0.077248.

> North Korea was supported by China and the Soviet Union, while South Korea was supported by the United Nations led by the United States under the auspices of the United Nations Command (UNC).

Source: [Korean War](https://en.wikipedia.org/wiki/Korean_War); embedding relevance=0.4643; E=0.000347; C=0.965311; N=0.034343.

> In the absence of the Soviet Union's representative, the UN Security Council denounced the invasion, calling on member...

Reviewer notes: 

## h26 / candidate_v1 / held_out

Claim: The Battle of Hastings happened in 1066 because of a secret treaty with China.

Reference: **INSUFFICIENT_EVIDENCE** — [hastings](https://www.english-heritage.org.uk/visit/places/1066-battle-of-hastings-abbey-and-battlefield/history-and-stories/history/). The Battle of Hastings took place in 1066; no secret Chinese treaty is established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `all_evidence_rejected`. Matches reference expectation: True.

Queries: ["Battle Hastings happened because secret treaty China", "\"Battle of Hastings\""]. Candidates: 24. Embedding status: healthy. Total: 1088.37 ms.

Search results: [{"query": "Battle Hastings happened because secret treaty China", "titles": ["Second Sino-Japanese War", "Christmas truce", "Korean War"]}, {"query": "\"Battle of Hastings\"", "titles": ["Battle of Hastings", "The Battle of Hastings (album)", "Harold Godwinson"]}]

No evidence passed selection; no fabricated NLI scores.

Reviewer notes: 

## h27 / baseline / held_out

Claim: Niger was a coastal country before 1900.

Reference: **INSUFFICIENT_EVIDENCE** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Niger coastal country before"]. Candidates: 2. Embedding status: healthy. Total: 1129.62 ms.

Search results: [{"query": "Niger coastal country before", "titles": ["Niger", "Lagos-Calabar Coastal Highway", "Niger Delta"]}]

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7541; E=0.001277; C=0.028746; N=0.969978.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7000; E=0.005119; C=0.221456; N=0.773425.

> Following the spread of Islam to the region, Niger was on the fringes of some states, including the Kanem–Bornu Empire and the Mali Empire before more significant parts of its territory became included in states such as the Sultanate of Agadez and the Songhai Empire.

Reviewer notes: 

## h27 / candidate_v1 / held_out

Claim: Niger was a coastal country before 1900.

Reference: **INSUFFICIENT_EVIDENCE** — [niger](https://auunmission.au.int/en/member-states/niger). Niger is landlocked in West Africa; an alleged pre-1900 coastline is not established here.

Experimental output: **INSUFFICIENT_EVIDENCE**; reason: `no_decisive_usable_evidence`. Matches reference expectation: True.

Queries: ["Niger coastal country before", "\"Niger\""]. Candidates: 24. Embedding status: healthy. Total: 848.31 ms.

Search results: [{"query": "Niger coastal country before", "titles": ["Niger", "Lagos-Calabar Coastal Highway", "Niger Delta"]}, {"query": "\"Niger\"", "titles": ["Niger", "Niger–Congo languages", "Niger River"]}]

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7541; E=0.001277; C=0.028746; N=0.969978.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7338; E=0.000466; C=0.936536; N=0.062998.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa. It is a unitary state bordered by Libya to the northeast, Chad to the east, Nigeria to the south, Benin and Burkina Faso to the southwest, Mali to the west and Algeria to the northwest.

Source: [Niger](https://en.wikipedia.org/wiki/Niger); embedding relevance=0.7099; E=0.001134; C=0.077834; N=0.921032.

> Niger, officially the Republic of the Niger, is a landlocked country in West Africa. It is a unitary state bordered by Libya to the northeast, Chad to the east, Nigeria to the south, Benin and Burkina Faso to the southwest, Mali to the west and Algeria to the northwest. It covers a land area of almost 1.27 million km2 (490,000 mi2), making it the sixth-largest country in Africa and the second-largest landlocked nation in Africa behind Chad.

Reviewer notes: 
