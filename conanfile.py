from conan import ConanFile
from conan.tools.cmake import CMake, CMakeToolchain, CMakeDeps, cmake_layout
from conan.tools.files import get


class LibevhtpConan(ConanFile):
    name = "libevhtp"
    version = "1.2.18"
    description = "NVIDIA Triton-patched libevhtp flexible HTTP server library"
    license = "BSD-3-Clause"
    url = "https://github.com/mc-nv/libevhtp"
    topics = ("http", "libevent", "triton")
    settings = "os", "compiler", "build_type", "arch"
    options = {
        "shared":         [True, False],
        "enable_tracing": [True, False],
    }
    default_options = {
        "shared":         False,
        "enable_tracing": False,
    }

    # Pinned to the initial Triton-patched import commit.
    # Update this SHA when a new tag is cut on mc-nv/libevhtp.
    _commit = "2c38944f560e8145b2aa94668234aea2c019a4bb"

    def requirements(self):
        self.requires("libevent/2.1.12")

    def source(self):
        get(self,
            f"https://github.com/mc-nv/libevhtp/archive/{self._commit}.tar.gz",
            strip_root=True)

    def layout(self):
        cmake_layout(self, src_folder=".")

    def generate(self):
        tc = CMakeToolchain(self)
        tc.variables["EVHTP_DISABLE_REGEX"] = True
        tc.variables["EVHTP_DISABLE_SSL"] = True
        tc.variables["EVHTP_TRITON_ENABLE_TRACING"] = self.options.enable_tracing
        tc.variables["BUILD_SHARED_LIBS"] = self.options.shared
        tc.generate()
        CMakeDeps(self).generate()

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def package(self):
        CMake(self).install()

    def package_info(self):
        self.cpp_info.set_property("cmake_file_name", "libevhtp")
        self.cpp_info.set_property("cmake_target_name", "libevhtp::evhtp")
        self.cpp_info.libs = ["evhtp"]
