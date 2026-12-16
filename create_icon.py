#!/usr/bin/env python3
"""
Create application icon for BetterGesture.
Generates ICO file with multiple sizes.
"""
from PIL import Image, ImageDraw
import os


def create_icon():
    """Create a multi-resolution ICO file."""
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    images = []

    for size in sizes:
        img = Image.new('RGBA', size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Scale factor
        scale = size[0] / 64.0

        # Background circle
        margin = int(2 * scale)
        draw.ellipse(
            [margin, margin, size[0] - margin, size[1] - margin],
            fill=(40, 40, 40, 255),
            outline=(100, 100, 100, 255),
            width=max(1, int(2 * scale))
        )

        # Palm
        palm_left = int(20 * scale)
        palm_top = int(30 * scale)
        palm_right = int(44 * scale)
        palm_bottom = int(55 * scale)
        draw.rectangle(
            [palm_left, palm_top, palm_right, palm_bottom],
            fill=(200, 180, 160, 255)
        )

        # Thumb
        thumb_left = int(16 * scale)
        thumb_top = int(35 * scale)
        thumb_right = int(28 * scale)
        thumb_bottom = int(48 * scale)
        draw.ellipse(
            [thumb_left, thumb_top, thumb_right, thumb_bottom],
            fill=(200, 180, 160, 255)
        )

        # Fingers
        for i in range(4):
            x = int(22 * scale) + i * int(5 * scale)
            draw.rectangle(
                [x, int(18 * scale), x + int(4 * scale), int(30 * scale)],
                fill=(200, 180, 160, 255)
            )

        # Green indicator dot (active state)
        dot_size = max(4, int(6 * scale))
        draw.ellipse(
            [size[0] - dot_size - int(2 * scale), size[1] - dot_size - int(2 * scale),
             size[0] - int(2 * scale), size[1] - int(2 * scale)],
            fill=(0, 255, 0, 255),
            outline=(0, 200, 0, 255),
            width=1
        )

        images.append(img)

    # Save as ICO
    output_path = os.path.join(os.path.dirname(__file__), 'icon.ico')
    images[0].save(
        output_path,
        format='ICO',
        sizes=[(img.width, img.height) for img in images],
        append_images=images[1:]
    )
    print(f"Icon created: {output_path}")

    # Also save PNG for reference
    png_path = os.path.join(os.path.dirname(__file__), 'icon.png')
    images[-1].save(png_path)
    print(f"PNG created: {png_path}")


if __name__ == '__main__':
    create_icon()