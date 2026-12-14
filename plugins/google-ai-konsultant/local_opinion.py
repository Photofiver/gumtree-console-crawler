"""Optional offline text model for Google AI Konsultant. No Google verdicts."""
import argparse
import json
import os
from time import perf_counter

MODELS = {
    "qwen": "Qwen/Qwen3-1.7B",
    "smol": "HuggingFaceTB/SmolLM2-1.7B-Instruct",
    "lfm": "LiquidAI/LFM2-1.2B",
}


class LocalOpinion:
    def __init__(self, name):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.name = MODELS[name]
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.tokenizer = AutoTokenizer.from_pretrained(self.name, trust_remote_code=False)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.name, trust_remote_code=False, use_safetensors=True,
            dtype=torch.float32, device_map="cpu"
        ).eval()

    def ask(self, question):
        import torch
        started = perf_counter()
        prompt = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": question}], tokenize=False,
            add_generation_prompt=True, enable_thinking=False)
        batch = self.tokenizer(prompt, return_tensors="pt", add_special_tokens=False)
        n = batch.input_ids.shape[-1]
        if n > 2048:
            raise ValueError("Input over 2048 tokens")
        with torch.inference_mode():
            result = self.model.generate(**batch, do_sample=False, max_new_tokens=48,
                                         pad_token_id=self.tokenizer.eos_token_id)
        answer = self.tokenizer.decode(result[0, n:], skip_special_tokens=True).strip()
        if not answer:
            raise RuntimeError("Empty response")
        return {"source": self.name, "answer": answer,
                "seconds": round(perf_counter() - started, 3)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("model", choices=MODELS)
    cli.add_argument("--test", action="store_true")
    args = cli.parse_args()
    t = perf_counter()
    engine = LocalOpinion(args.model)
    print("MODEL_READY", engine.name, round(perf_counter() - t, 3), flush=True)
    if args.test:
        samples = [
            ("Ile wynosi 47 razy 6? Odpowiedz samą liczbą.", "282"),
            ("Podaj stolicę Polski. Tylko nazwa miasta.", "warszawa"),
            ("Przetłumacz na angielski słowo 'kot'. Podaj tylko jedno słowo.", "cat"),
            ("Wypisz tylko drugie słowo z listy: jabłko, gruszka, banan.", "gruszka"),
        ]
        for i, (prompt, target) in enumerate(samples):
            row = engine.ask(prompt)
            row["exact"] = row["answer"].strip(" .!\n").casefold() == target
            print("CASE", i, json.dumps(row, ensure_ascii=False), flush=True)
    else:
        import sys
        for line in sys.stdin:
            if line.strip():
                print(json.dumps(engine.ask(line.strip()), ensure_ascii=False), flush=True)
