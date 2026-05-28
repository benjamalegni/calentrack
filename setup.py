from setuptools import find_packages, setup


setup(
    name="calentrack",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "caldav==1.3.9",
        "scikit-learn>=1.3.0",
        "nltk>=3.8.0",
    ],
    python_requires=">=3.11",
)
