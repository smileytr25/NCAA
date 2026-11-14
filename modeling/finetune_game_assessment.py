# /// script
# requires-python = ">=3.10"
# dependencies = ["trl>=0.19", "peft>=0.15", "transformers>=4.53", "datasets>=3.6", "accelerate>=1.8", "huggingface_hub>=0.33"]
# ///
"""LoRA fine-tune for Courtside postgame assessments (runs on Hugging Face Jobs).

Training rows come from ``python -m utility.assessment_jobs export-training``:
chat messages (system rules + frozen evidence packet) followed by a validated,
fully cited assessment. Upload that JSONL as a *private* dataset, then run:

    hf jobs uv run --flavor a10g-large --timeout 2h --secrets HF_TOKEN \\
        modeling/finetune_game_assessment.py \\
        --dataset <you>/courtside-game-assessments --output <you>/courtside-assessor-lora

The merged model is pushed to ``--output``-merged so it can be deployed with
one click to a (private) Inference Endpoint; point the app at it with
GAME_ASSESSMENT_BASE_URL=<endpoint>/v1 and GAME_ASSESSMENT_MODEL=<repo id>.
Nothing runs on this machine.
"""
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dataset', required=True, help='Private Hub dataset with a "messages" column')
    parser.add_argument('--output', required=True, help='Hub repo for the LoRA adapter')
    parser.add_argument('--base-model', default='Qwen/Qwen3-4B-Instruct-2507')
    parser.add_argument('--epochs', type=float, default=3)
    parser.add_argument('--learning-rate', type=float, default=1e-4)
    parser.add_argument('--max-length', type=int, default=12288)
    args = parser.parse_args()

    from datasets import load_dataset
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    data = load_dataset(args.dataset, split='train')
    if len(data) < 20:
        raise SystemExit(f'Only {len(data)} examples; collect at least ~50 validated assessments before training.')
    split = data.train_test_split(test_size=0.1, seed=7)
    config = SFTConfig(
        output_dir='courtside-assessor', num_train_epochs=args.epochs, learning_rate=args.learning_rate,
        per_device_train_batch_size=1, gradient_accumulation_steps=8, gradient_checkpointing=True,
        max_length=args.max_length, assistant_only_loss=True, bf16=True, logging_steps=5,
        eval_strategy='epoch', save_strategy='epoch', push_to_hub=True, hub_model_id=args.output,
        hub_private_repo=True, hub_strategy='every_save', report_to='none', seed=7)
    trainer = SFTTrainer(model=args.base_model, args=config, train_dataset=split['train'], eval_dataset=split['test'],
                         peft_config=LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules='all-linear',
                                                task_type='CAUSAL_LM'))
    trainer.train()
    trainer.push_to_hub()
    merged = trainer.model.merge_and_unload()
    merged.push_to_hub(args.output + '-merged', private=True)
    trainer.processing_class.push_to_hub(args.output + '-merged', private=True)


if __name__ == '__main__':
    main()
