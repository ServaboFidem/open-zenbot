import React from 'react';
import { Tab, TabList } from '@fluentui/react-components';

// Settings > Memory: General (profile, file imports, rebuild, dreaming, prompt refinements) and Knowledgebase
// (Obsidian detection, CLI status, vault selection, and Librarian bot + Obsidian skills).
export function MemoryPage({ tab, onTab, general, knowledgebase }) {
  return <>
    <TabList selectedValue={tab} className="skills-tabs" aria-label="Memory sections" onTabSelect={(_, d) => onTab(d.value)}>
      <Tab value="main">General</Tab>
      <Tab value="knowledgebase">Knowledgebase</Tab>
    </TabList>
    {tab === 'knowledgebase' ? knowledgebase : general}
  </>;
}
