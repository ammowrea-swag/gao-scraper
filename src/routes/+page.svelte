<script>
  import { base } from '$app/paths';

  let reports = $state([]);
  let loading = $state(true);
  let error = $state('');

  function formatDate(dateString) {
    if (!dateString) return 'Unknown date';
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateString);
    if (!match) return dateString;
    const [, year, month, day] = match;
    return `${month}-${day}-${year}`;
  }

  function requestingDepartment(report) {
    if (Array.isArray(report?.agency_tags) && report.agency_tags.length > 0) {
      return report.agency_tags[0];
    }
    if (Array.isArray(report?.topics) && report.topics.length > 0) {
      return report.topics[0];
    }
    return 'Department unavailable';
  }

  async function loadReports() {
    loading = true;
    error = '';

    try {
      const response = await fetch(`${base}/reports.json`);

      if (!response.ok) {
        throw new Error(`Could not load reports.json (${response.status})`);
      }

      const data = await response.json();
      reports = Array.isArray(data) ? data : [];
    } catch (err) {
      error = err instanceof Error ? err.message : 'Failed to load reports.';
      reports = [];
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    loadReports();
  });
</script>

<svelte:head>
  <title>GAO Report Tracker</title>
  <meta name="description" content="Latest GAO reports and testimonies scraped into reports.json." />
</svelte:head>

<main>
  <h1 class="headline">GAO Report Tracker</h1>

  <p class="subcopy">
    This page reads <strong>static/reports.json</strong>. To refresh data, run:
    <code>python3 gao_scraper.py</code>
  </p>

  {#if loading}
    <p>Loading reports…</p>
  {:else if error}
    <p>{error}</p>
  {:else if reports.length === 0}
    <p>No reports found yet. Run the scraper first.</p>
  {:else}
    <p class="report-count">Showing {reports.length} reports.</p>
    <ul class="report-list">
      {#each reports as report}
        <li>
          <span class="report-date">{formatDate(report.published_date)}</span>
          <a class="report-title" href={report.url} target="_blank" rel="noreferrer"
            >{report.title || report.id}</a
          >
          <span class="report-department">{requestingDepartment(report)}</span>
        </li>
      {/each}
    </ul>
  {/if}
</main>

<style lang="scss">
  @use '$lib/styles' as *;

  main {
    max-width: var(--max-width);
    margin: 0 auto;
    padding: var(--spacing-xl) var(--spacing-md) var(--spacing-xxl);
  }

  .headline {
    text-align: center;
    margin-bottom: var(--spacing-xs);
    letter-spacing: var(--letter-spacing-tight);
  }

  .subcopy {
    text-align: center;
    font-size: var(--font-size-sm);
    font-style: italic;
    color: var(--color-text);
    opacity: 0.8;
    margin-bottom: var(--spacing-lg);
  }

  .report-count {
    margin-bottom: var(--spacing-sm);
    font-size: var(--font-size-sm);
  }

  .report-list {
    padding-left: 1.25rem;
    display: grid;
    gap: var(--spacing-sm);
  }

  .report-list li {
    display: grid;
    gap: var(--spacing-xxs);
  }

  .report-date {
    font-size: var(--font-size-sm);
    font-weight: var(--font-weight-semibold);
  }

  .report-title {
    font-size: var(--font-size-lg);
    line-height: var(--leading-snug);
    text-decoration-thickness: 1px;
  }

  .report-department {
    font-size: var(--font-size-sm);
    color: var(--color-text);
    opacity: 0.8;
  }

  @include mobile {
    main {
      padding-top: var(--spacing-lg);
    }

    .report-title {
      font-size: var(--font-size-base);
    }
  }
</style>
