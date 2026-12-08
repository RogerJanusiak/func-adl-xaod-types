#include <gtest/gtest.h>
#include <fstream>
#include "helper_files.hpp"
#include "normalize.hpp"
#include "util_string.hpp"

TEST(extractor_support, normalize_namespaces) {
    EXPECT_EQ(normalize_typename("xAOD::Outer::Inner"), "xAOD.Outer.Inner");
    EXPECT_EQ(normalize_typename("int"), "int");
}

TEST(extractor_support, strip_only_matching_boundaries) {
    EXPECT_EQ(remove_prefix("xAOD::Jet", "xAOD::"), "Jet");
    EXPECT_EQ(remove_prefix("Jet", "longer"), "Jet");
    EXPECT_EQ(remove_prefix("Jet", "t"), "Jet");
    EXPECT_EQ(remove_postfix("Jet_v1", "_v1"), "Jet");
    EXPECT_EQ(remove_postfix("Jet", "longer"), "Jet");
    EXPECT_EQ(trim("   Jet Container   "), "Jet Container");
    EXPECT_EQ(trim("    "), "");
}

TEST(extractor_support, rejects_missing_metadata_and_incomplete_release) {
    EXPECT_THROW(parse_release("22.2"), std::runtime_error);
    metadata_file_finder finder("22.2.113", "../tests/metadata/");
    EXPECT_THROW(finder("absent.txt"), std::runtime_error);
}

TEST(extractor_support, embeds_helper_source_and_imports_in_yaml) {
    YAML::Emitter out;
    out << YAML::BeginMap;
    metadata_file_finder finder("25.2.80", "../metadata/");
    emit_helper_files(out, finder);
    out << YAML::EndMap;
    auto files = YAML::Load(out.c_str())["files"];
    ASSERT_TRUE(files.IsSequence());
    bool found_trigger = false, found_pileup = false;
    for (const auto &file : files) {
        const auto name = file["name"].as<std::string>();
        SCOPED_TRACE(name);
        std::ifstream source(finder(remove_prefix(name, "templates/")));
        ASSERT_TRUE(source.is_open());
        std::vector<std::string> lines;
        for (std::string line; std::getline(source, line); ) {
            line.erase(line.find_last_not_of(" \t\r\n\f\v") + 1);
            lines.push_back(line);
        }
        EXPECT_EQ(file["contents"].as<std::vector<std::string>>(), lines);
        if (name == "trigger.py") {
            found_trigger = true;
            ASSERT_GT(file["init_lines"].size(), 0u);
            EXPECT_EQ(file["init_lines"][0].as<std::string>(), "from .trigger import tdt_chain_fired");
        }
        if (name == "templates/pileup_tool.py.jinja") found_pileup = true;
    }
    EXPECT_TRUE(found_trigger);
    EXPECT_TRUE(found_pileup);
}
