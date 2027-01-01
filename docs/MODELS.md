# Models and how to change them

## Built in

| Job | Model | Licence |
|---|---|---|
| Conversation, planning, vision | Qwen3.5 9B Q4_K_M with mmproj | Apache 2.0 |
| Icons without words | UI-Venus 1.5 2B Q4_K_M | Apache 2.0 |
| English hearing | Parakeet TDT 0.6B v3 | CC BY 4.0 |
| Russian hearing | GigaAM v3 | MIT |
| English voice | Kokoro v1.0, Jarvis blend | Apache 2.0 |
| Russian voice | Silero v5.6 | CC BY-NC-SA 4.0, personal use |
| Wake word | Sherpa KWS, openWakeWord | Apache 2.0, models CC BY-NC-SA 4.0 |
| Music matching | multilingual-e5-small | MIT |
| Search by meaning | potion-multilingual-128M, a table and no running model | MIT |

Sizes, sources and checksums are in `components.py`.

## How a model is recommended

`recommend.py` takes the ranked list that all-uncensored-ai publishes every week (cached for three days, a copy is shipped for offline use) and for each model:

1. **Fit.** File × 1.08 + 0.9 GB + vision part, against video memory minus 2 GB for Windows. Otherwise card and memory together, otherwise it is left out.
2. **Quality.** Three quarters knowledge and reasoning (NatInt), one quarter hard questions answered, as a rank within the list. Smaller quantisation costs a little.
3. **Speed.** From a measurement on this PC (Models, Measure speed) scaled by active weights. Without one, only the size of the active weights counts and no number is shown.
4. **Facts from the model page.** Architecture must be in the installed engine, and tool support, context length, a way to answer without thinking aloud, and the licence count as well.
5. **Profile** decides how quality and speed are weighed. Only Maximum allows a model that is split between card and memory.

The model every Jarvis prompt was tested with gets a small bonus and says so in its reasons. Other models have to pass a structured-answer test before a switch is kept, but their judgement in tasks was not tested.

## Changing it

- **Models, Discover:** pick from the list, or paste any GGUF page from Hugging Face.
- **Models, On this PC:** the switch loads a model, tests it and goes back if it fails. Models from Ollama, LM Studio and Jan appear here too.
- **Model folder** chooses the drive for new downloads.
- To use another built-in part, change its entry in `components.py`: files with size and checksum, `step` to unpack, `test` to prove it.
