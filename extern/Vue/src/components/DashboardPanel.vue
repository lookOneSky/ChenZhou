<script setup>
import AppIcon from "./AppIcon.vue";

defineProps({
  title: { type: String, required: true },
  icon: { type: String, default: "Layers" },
  badge: { type: String, default: "" },
  badgeClass: { type: String, default: "" },
});
</script>

<template>
  <section class="panel">
    <div class="section-head">
      <h2><AppIcon :name="icon" :size="20" />{{ title }}</h2>
      <slot name="header">
        <span v-if="badge" class="badge" :class="badgeClass">{{ badge }}</span>
      </slot>
    </div>
    <slot />
  </section>
</template>
