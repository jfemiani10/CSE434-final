Your Manim code for one scene of an explainer video renders, but an automatic layout check found problems that make it hard to read. Fix the layout.

## Original task

$original_prompt

## Your code

```python
$code
```

## Layout problems found

$defects

## Instructions

- Fix these problems by moving, resizing or spacing objects (for example `next_to`, `to_edge`, `arrange`, `shift`, `scale`, or a smaller `font_size`). Keep labels close to what they label without covering it.
- Keep everything inside the frame: x from -$frame_x to $frame_x, y from -$frame_y to $frame_y.
- Keep the scene's content, animations and the class name `$class_name`. Don't remove objects to make the problems go away.
- Make sure the code still runs on Manim Community Edition v$manim_version.
- Return the complete corrected file as one Python code block.
