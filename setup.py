from setuptools import setup, find_packages
from pathlib import Path

# Read README
readme_path = Path(__file__).parent / "README.md"
long_description = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""

# Read requirements
requirements_path = Path(__file__).parent / "requirements.txt"
requirements = []
if requirements_path.exists():
    requirements = requirements_path.read_text().strip().split('\n')

setup(
    name="bettergesture",
    version="2.0.0",
    author="BetterGesture Contributors",
    author_email="",
    description="Advanced hand gesture control for Windows",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/rickviper/BetterGesture",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Operating System :: Microsoft :: Windows",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Desktop Environment",
        "Topic :: Multimedia :: Video :: Capture",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.0",
            "black>=23.0",
            "flake8>=6.0",
            "mypy>=1.0",
        ],
        "build": [
            "pyinstaller>=6.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "bettergesture=main:main",
        ],
        "gui_scripts": [
            "bettergesture-gui=main:main",
        ],
    },
    include_package_data=True,
    package_data={
        "": ["*.ico", "*.png", "*.yaml", "*.yml"],
    },
    data_files=[
        ("share/applications", ["bettergesture.desktop"]) if False else [],
    ],
)