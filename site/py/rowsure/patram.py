"""Frozen Patram adapter. Import GPU dependencies only on the worker."""
import hashlib
import time
from pathlib import Path

MODEL_ID = 'bharatgenai/Patram1.5-7B'
REVISION = '02bef1fe7f87ee19288aacca852a7314567e3d96'


def hash_files(root):
    hashes = {}
    for path in sorted(Path(root).rglob('*')):
        if path.is_file() and '.cache' not in path.parts:
            with path.open('rb') as stream:
                hashes[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return hashes


def load(snapshot, *, precision='fp16'):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    if precision not in ('fp16', 'bf16'):
        raise ValueError(f'Unsupported precision: {precision}')
    count = torch.cuda.device_count()
    kwargs = dict(trust_remote_code=True, local_files_only=True)
    processor = AutoProcessor.from_pretrained(snapshot, use_fast=False, **kwargs)
    if precision == 'fp16':
        if count != 2 or any('T4' not in torch.cuda.get_device_name(i) for i in range(2)):
            raise RuntimeError('Expected two visible T4 GPUs')
        model = AutoModelForImageTextToText.from_pretrained(
            snapshot, torch_dtype=torch.float16, device_map='auto',
            max_memory={0: '13GiB', 1: '13GiB'}, **kwargs).eval()
        devices = {str(x).removeprefix('cuda:') for x in model.hf_device_map.values()}
        if devices != {'0', '1'}:
            raise RuntimeError(f'Unexpected placement: {devices}')
    else:
        if count < 1:
            raise RuntimeError('Expected at least one CUDA GPU for BF16')
        model = AutoModelForImageTextToText.from_pretrained(
            snapshot, torch_dtype=torch.bfloat16, device_map='auto', **kwargs).eval()
    model.requires_grad_(False)
    return processor, model


def prepare(processor, model, image, prompt):
    messages = [{'role': 'user', 'content': [{'type': 'image'}, {'type': 'text', 'text': prompt}]}]
    chat = processor.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=chat, images=[image.convert('RGB')], return_tensors='pt').to(model.device)
    return chat, inputs


def ask(processor, model, image, prompt, cap=512, *, scores=True):
    import torch

    chat, inputs = prepare(processor, model, image, prompt)
    n = inputs['input_ids'].shape[1]
    if cap < 1 or n + cap > 32768:
        raise ValueError('context limit')
    n_gpus = torch.cuda.device_count()
    for i in range(n_gpus):
        torch.cuda.synchronize(i)
        torch.cuda.reset_peak_memory_stats(i)
    start = time.perf_counter()
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=cap, do_sample=False,
                             return_dict_in_generate=True, output_scores=scores)
    for i in range(n_gpus):
        torch.cuda.synchronize(i)
    elapsed = time.perf_counter() - start
    seq = out.sequences
    if not torch.equal(seq[:, :n], inputs['input_ids']):
        raise RuntimeError('generation prefix mismatch')
    suffix = seq[:, n:]
    raw = processor.post_process_image_text_to_text(suffix)[0]
    ids = suffix[0].tolist()
    token_scores = []
    if scores:
        previous = ''
        for index, logits in enumerate(out.scores):
            probability = torch.softmax(logits[0].float(), dim=-1)[ids[index]].item()
            prefix = processor.tokenizer.decode(ids[:index+1], skip_special_tokens=True,
                                                 clean_up_tokenization_spaces=False)
            aligned = prefix.startswith(previous) and raw.startswith(prefix)
            token_scores.append({'token_id': ids[index], 'probability': probability,
                                 'char_start': len(previous) if aligned else None,
                                 'char_end': len(prefix) if aligned else None})
            previous = prefix
    return dict(raw_text=raw, input_ids=inputs['input_ids'][0].tolist(), chat=chat,
                pixel_shape=list(inputs['pixel_values'].shape), image_size=list(image.size),
                n_in_tokens=n, n_out_tokens=len(ids), output_ids=ids,
                last_token_ids=ids[-8:], hit_cap=len(ids) >= cap,
                elapsed_seconds=elapsed, tokens_per_second=len(ids)/max(elapsed, 1e-9),
                token_scores=token_scores, fault='TOKEN_CAP' if len(ids) >= cap else (
                    'EMPTY_TEXT' if not raw.strip() else None),
                memory=[{'allocated': torch.cuda.max_memory_allocated(i),
                         'reserved': torch.cuda.max_memory_reserved(i)} for i in range(n_gpus)])
