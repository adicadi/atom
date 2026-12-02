/** Locale-owned SolidCraft tab copy. */

/** English dictionary; its keys are the dictionary key set. */
export const en = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'Model 3D parts with the agent',
  'frame.title': 'SolidCraft model',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<string, string>

/** SolidCraft dictionary key union. */
export type SolidcraftKey = keyof typeof en

/** Chinese dictionary with the same keys. */
export const zh = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': '与智能体一起构建三维零件',
  'frame.title': 'SolidCraft 模型',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** Japanese dictionary with the same keys. */
export const ja = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'エージェントと 3D 部品をモデリング',
  'frame.title': 'SolidCraft モデル',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** Spanish dictionary with the same keys. */
export const es = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'Modela piezas 3D con el agente',
  'frame.title': 'Modelo de SolidCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** French dictionary with the same keys. */
export const fr = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'Modéliser des pièces 3D avec l’agent',
  'frame.title': 'Modèle SolidCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** German dictionary with the same keys. */
export const de = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': '3D-Teile mit dem Agenten modellieren',
  'frame.title': 'SolidCraft-Modell',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** Russian dictionary with the same keys. */
export const ru = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'Моделируйте 3D-детали вместе с агентом',
  'frame.title': 'Модель SolidCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** Portuguese dictionary with the same keys. */
export const pt = {
  'type.label': 'SolidCraft',
  'guide.title': 'SolidCraft',
  'guide.description': 'Modele peças 3D com o agente',
  'frame.title': 'Modelo do SolidCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<SolidcraftKey, string>

/** Locale namespace of this plugin. */
export const NS = 'solidcraft'

declare module '@deepseek-ai/dsh-client-ui-slots/client' {
  interface LocaleNamespaceMap {
    /** SolidCraft tab labels. */
    solidcraft: SolidcraftKey
  }
}
