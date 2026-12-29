// SPDX-License-Identifier: GPL-2.0-only
// Keep GCC's logical source names stable when reproducing a kernel in a
// different working tree. Only the release prefix in ordinary source
// locations changes. The original GCC callback, include search, function
// bodies, line numbers, and all profile checks remain in effect.
#include <map>
#include <string>
#include <cstring>
#include "gcc-plugin.h"
#include "plugin-version.h"
#include "input.h"
#include "cpplib.h"
#include "c-family/c-pragma.h"

int plugin_is_GPL_compatible;
static std::string current, recorded;
static unsigned next_map;
static std::map<const char *,std::string> names;

static void coordinates(void *,void *)
{
  if (!line_table) return;
  const unsigned limit = LINEMAPS_ORDINARY_USED(line_table);
  for (; next_map < limit; ++next_map) {
    auto *map = LINEMAPS_ORDINARY_MAP_AT(line_table,next_map);
    const char *name = LINEMAP_FILE(map);
    if (!name || std::strncmp(name,current.c_str(),current.size())) continue;
    auto &target=names[name];
    if (target.empty()) target=recorded + (name+current.size());
    map->to_file=target.c_str();
  }
}
static void (*previous)(cpp_reader *, const line_map_ordinary *);
static void entered(cpp_reader *r,const line_map_ordinary *m)
{
  coordinates(nullptr,nullptr);
  if (previous) previous(r,m);
}
static void start(void *,void *)
{
  coordinates(nullptr,nullptr);
  if (!parse_in) return;
  auto *cb=cpp_get_callbacks(parse_in);
  previous=cb->file_change;
  cb->file_change=entered;
}
int plugin_init(struct plugin_name_args *info, struct plugin_gcc_version *version)
{
  if (!plugin_default_version_check(version,&gcc_version)) return 1;
  const char *from=getenv("LENS_CURRENT_SOURCE");
  const char *to=getenv("LENS_RECORDED_SOURCE");
  if (info->argc || !from || !to || *from!='/' || *to!='/') return 1;
  current=from;
  recorded=to;
  current+="/";
  recorded+="/";
  if (current==recorded) return 0;
  register_callback(info->base_name,PLUGIN_START_UNIT,start,nullptr);
  register_callback(info->base_name,PLUGIN_FINISH_DECL,coordinates,nullptr);
  register_callback(info->base_name,PLUGIN_PRE_GENERICIZE,coordinates,nullptr);
  register_callback(info->base_name,PLUGIN_ALL_IPA_PASSES_START,coordinates,nullptr);
  return 0;
}
