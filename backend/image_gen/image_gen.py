import base64
import io
import logging

logger = logging.getLogger(__name__)

_pipeline = None


def _get_pipeline():
    global _pipeline
    if _pipeline is None:
        logger.info("[image_gen] Loading Stable Diffusion pipeline (first request — this may take a while)...")
        from diffusers import StableDiffusionPipeline
        import torch

        _pipeline = StableDiffusionPipeline.from_pretrained(
            "runwayml/stable-diffusion-v1-5",
            torch_dtype=torch.float32,
            safety_checker=None,
            requires_safety_checker=False,
        )
        _pipeline = _pipeline.to("cpu")
        logger.info("[image_gen] Pipeline loaded and ready.")
    return _pipeline


def generate_image(description: str, progress_queue=None) -> str:
    """
    Generate a chart image from a text description using Stable Diffusion.
    Returns a base64-encoded PNG string (no data-URI prefix).
    Model is loaded lazily on the first call and cached for subsequent requests.

    If progress_queue is provided, puts ('progress', int) tuples as each
    inference step completes so the caller can stream progress to the client.
    """
    pipeline = _get_pipeline()

    logger.info(f"[image_gen] Generating image for description: {description[:120]!r}...")

    num_steps = 20

    def on_step_end(pipe, step, timestep, callback_kwargs):
        if progress_queue is not None:
            progress = int((step + 1) / num_steps * 100)
            progress_queue.put(("progress", progress))
        return callback_kwargs

    result = pipeline(
        description,
        num_inference_steps=num_steps,
        guidance_scale=7.5,
        height=512,
        width=768,
        callback_on_step_end=on_step_end,
    )

    image = result.images[0]

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)

    encoded = base64.b64encode(buf.read()).decode("utf-8")
    logger.info("[image_gen] Image generated successfully.")
    return encoded
