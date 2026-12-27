"""AI Mode's built-in test: teach a small network to recognise drawn shapes.

It makes its own pictures, so nothing is downloaded. It shows that training,
saving and loading work, and how many pictures per second this PC manages.
"""
import sys
import time

import torch
from torch import nn

SIZE, BATCH = 32, 256


def pictures(count, device, seed):
    """Noisy pictures of a filled square (0), a disc (1) or a cross (2)."""
    chance = torch.Generator(device="cpu").manual_seed(seed)
    kind = torch.randint(0, 3, (count,), generator=chance)
    middle = torch.randint(10, 22, (count, 2), generator=chance).float()
    size = torch.randint(5, 9, (count,), generator=chance).float()
    line = torch.arange(SIZE).float()
    y = (line.view(1, SIZE, 1) - middle[:, 0].view(-1, 1, 1)).abs()
    x = (line.view(1, 1, SIZE) - middle[:, 1].view(-1, 1, 1)).abs()
    s = size.view(-1, 1, 1)
    shapes = torch.stack([(x < s) & (y < s), x ** 2 + y ** 2 < s ** 2,
                          ((x < 2) & (y < s)) | ((y < 2) & (x < s))])
    image = shapes[kind, torch.arange(count)].float() + 0.3 * torch.randn(count, SIZE, SIZE, generator=chance)
    return image.unsqueeze(1).to(device), kind.to(device)


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("Using", torch.cuda.get_device_name() if device == "cuda" else f"the processor ({torch.get_num_threads()} threads)")
    torch.manual_seed(1)
    model = nn.Sequential(nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2), nn.Conv2d(16, 32, 3, padding=1),
                          nn.ReLU(), nn.MaxPool2d(2), nn.Flatten(), nn.Linear(32 * 8 * 8, 3)).to(device)
    optimizer = torch.optim.Adam(model.parameters(), 3e-3)
    images, kinds = pictures(4096, device, 1)
    test_images, test_kinds = pictures(1024, device, 2)          # never used for training
    start, steps, shown = time.time(), 0, 0
    while time.time() - start < seconds:
        pick = torch.randint(0, len(images), (BATCH,), device=device)
        loss = nn.functional.cross_entropy(model(images[pick]), kinds[pick])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        steps += 1
        if time.time() - shown > 2:
            shown = time.time()
            print(f"step {steps}  error {loss.item():.4f}")
    if device == "cuda":
        torch.cuda.synchronize()
    speed = steps * BATCH / (time.time() - start)
    torch.save(model.state_dict(), "sample-model.pt")
    model.load_state_dict(torch.load("sample-model.pt", weights_only=True))
    model.eval()
    with torch.no_grad():
        right = (model(test_images).argmax(1) == test_kinds).float().mean().item()
    print(f"Finished: {right:.1%} of new pictures recognised, {speed:,.0f} pictures per second")
    works = right > 0.6                      # guessing gives 33%
    print("Training, saving and loading work on this PC." if works else "The model learned too little: something is wrong.")
    return 0 if works else 1


if __name__ == "__main__":
    sys.exit(main())
