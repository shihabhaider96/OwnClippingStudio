import { createRouter, createWebHistory, type Router } from 'vue-router'
import ClipSettingsView from '@/features/clip-settings/ClipSettingsView.vue'
import ResultsView from '@/features/results/ResultsView.vue'
import SourceView from '@/features/source/SourceView.vue'
import StyleView from '@/features/style/StyleView.vue'
import { STEP_PATHS } from './steps'

/** Builds the router; a factory so tests can pass an in-memory history. */
export function createAppRouter(history = createWebHistory()): Router {
  return createRouter({
    history,
    routes: [
      { path: '/', redirect: STEP_PATHS.source },
      { path: STEP_PATHS.source, name: 'source', component: SourceView },
      { path: STEP_PATHS.clips, name: 'clips', component: ClipSettingsView },
      { path: STEP_PATHS.style, name: 'style', component: StyleView },
      { path: STEP_PATHS.results, name: 'results', component: ResultsView },
    ],
  })
}
