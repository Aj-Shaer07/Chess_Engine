from pybind11.setup_helpers import Pybind11Extension
from setuptools import setup

setup(
    packages=[],
    ext_modules=[Pybind11Extension(
        "_evergreen", ["bindings.cpp"], cxx_std=17,
        depends=["board.hpp", "evaluation.hpp", "nnue.hpp", "context.hpp", "search.hpp"],
    )],
)
